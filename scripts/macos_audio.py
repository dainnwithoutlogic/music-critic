"""Audio-only ScreenCaptureKit adapter for explicitly requested macOS sessions."""
from contextlib import contextmanager
import math
import queue
import time

import CoreAudio as ca
import CoreMedia as cm
import dispatch
import Foundation as ns
import numpy as np
import objc
import Quartz
import ScreenCaptureKit as sc


RATE, CHANNELS = 48000, 2
BLOCK_BYTES = RATE // 20 * CHANNELS * 2
PERMISSION = ("请在系统设置 → 隐私与安全性 → 录屏与系统录音中检查本次运行应用的权限，"
              "按系统提示重新打开应用后再试。")


def configuration():
    config = sc.SCStreamConfiguration.alloc().init()
    config.setCapturesAudio_(True)
    config.setExcludesCurrentProcessAudio_(True)
    config.setSampleRate_(RATE)
    config.setChannelCount_(CHANNELS)
    if hasattr(config, "setCaptureMicrophone_"):
        config.setCaptureMicrophone_(False)
    return config


def probe():
    """No enumeration, permission prompt, stream creation or access to sound."""
    config = configuration()
    return dict(backend="ScreenCaptureKit", mode="sound", requires="--sound",
                screen_preflight=bool(Quartz.CGPreflightScreenCaptureAccess()),
                rate=config.sampleRate(), channels=config.channelCount(),
                microphone=False, screen_output=False)


def pcm(sample):
    """Copy CoreMedia PCM, respecting planar stereo and channel alignment."""
    n = cm.CMSampleBufferGetNumSamples(sample)
    desc = cm.CMAudioFormatDescriptionGetStreamBasicDescription(
        cm.CMSampleBufferGetFormatDescription(sample))
    flags = desc.mFormatFlags
    planar = bool(flags & ca.kAudioFormatFlagIsNonInterleaved)
    floating = bool(flags & ca.kAudioFormatFlagIsFloat)
    width = 4 if floating else 2
    if (desc.mFormatID != ca.kAudioFormatLinearPCM or desc.mSampleRate != RATE
            or desc.mChannelsPerFrame != CHANNELS or not 0 < n <= RATE
            or flags & ca.kAudioFormatFlagIsBigEndian
            or not (floating or flags & ca.kAudioFormatFlagIsSignedInteger)
            or desc.mBitsPerChannel != 8 * width
            or desc.mBytesPerFrame != width * (1 if planar else CHANNELS)):
        raise ValueError("系统音频格式变化，已停止。")
    planes = ca.AudioBufferList(num_buffers=CHANNELS if planar else 1)
    for i in range(len(planes)):
        planes[i].mNumberChannels = 1 if planar else CHANNELS
        planes[i].create_buffer(n * desc.mBytesPerFrame)
    if cm.CMSampleBufferCopyPCMDataIntoAudioBufferList(sample, 0, n, planes):
        raise ValueError("读取系统音频失败。")
    arrays = [np.frombuffer(planes[i].mData, dtype="<f4" if floating else "<i2")
              for i in range(len(planes))]
    values = np.column_stack(arrays) if planar else arrays[0]
    if floating:
        values = np.rint(np.clip(values, -1, 32767/32768) * 32768).astype("<i2")
    if values.size != n * CHANNELS:
        raise ValueError("系统音频帧不完整。")
    return values.tobytes()


def error_text(error):
    if error is None:
        return "系统已停止回录。"
    if error.code() == sc.SCStreamErrorUserDeclined:
        return "macOS 未允许系统音频录制。" + PERMISSION
    return f"ScreenCaptureKit ({error.code()}): {error.localizedDescription()}"


class MusicCriticAudioOutput(ns.NSObject, protocols=[
        objc.protocolNamed("SCStreamOutput"), objc.protocolNamed("SCStreamDelegate")]):
    """One serial callback queue, bounded to at most six seconds of audio."""

    def init(self):
        self = objc.super(MusicCriticAudioOutput, self).init()
        if self is not None:
            self.blocks = queue.Queue(maxsize=120)
            self.tail = bytearray()
            self.failure = None
            self.next_pts = None
            self.active = False
        return self

    def stream_didStopWithError_(self, stream, error):
        self.failure = error_text(error)

    def stream_didOutputSampleBuffer_ofType_(self, stream, sample, kind):
        if not self.active or self.failure or kind != sc.SCStreamOutputTypeAudio:
            return
        try:
            if not cm.CMSampleBufferDataIsReady(sample) or not cm.CMSampleBufferIsValid(sample):
                raise ValueError("系统音频样本无效。")
            data = pcm(sample)
            pts = cm.CMTimeGetSeconds(cm.CMSampleBufferGetPresentationTimeStamp(sample))
            if not math.isfinite(pts) or (self.next_pts is not None
                                          and abs(pts - self.next_pts) > .05):
                raise ValueError("系统音频时间戳不连续，不能确认完整性。")
            self.next_pts = pts + len(data) / (RATE * CHANNELS * 2)
            self.tail.extend(data)
            while len(self.tail) >= BLOCK_BYTES:
                self.blocks.put_nowait(bytes(self.tail[:BLOCK_BYTES]))
                del self.tail[:BLOCK_BYTES]
        except queue.Full:
            self.failure = "处理系统音频时发生溢出，已停止。"
        except Exception as exc:  # Never raise through an Objective-C callback.
            self.failure = f"系统音频接收失败：{exc}"


def _wait(register, timeout):
    """Service macOS main-queue notifications even when launched from a CLI."""
    results = []
    try:
        register(lambda *args: results.append(args))
    except objc.error as exc:
        raise RuntimeError(f"ScreenCaptureKit 调用失败：{exc}") from exc
    deadline = time.monotonic() + timeout
    while not results:
        if time.monotonic() >= deadline:
            raise RuntimeError("等待 macOS 响应超时。" + PERMISSION)
        with objc.autorelease_pool():
            ns.NSRunLoop.currentRunLoop().runUntilDate_(ns.NSDate.dateWithTimeIntervalSinceNow_(.025))
    *values, error = results[0]
    if error is not None:
        raise RuntimeError(error_text(error))
    return values[0] if values else None


def _filter(content, bundle):
    displays = content.displays()
    if not displays:
        raise RuntimeError("未找到可供 ScreenCaptureKit 使用的显示器。")
    selector = sc.SCContentFilter.alloc()
    if bundle:
        apps = [app for app in content.applications() if app.bundleIdentifier() == bundle]
        if not apps:
            raise RuntimeError("未找到指定应用，未切换到全系统回录。")
        return selector.initWithDisplay_includingApplications_exceptingWindows_(displays[0], apps, [])
    return selector.initWithDisplay_excludingWindows_(displays[0], [])


@contextmanager
def capture(bundle=None):
    enumerate_content = (
        sc.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_
    )
    content = _wait(lambda done: enumerate_content(True, False, done), 60)
    sink = MusicCriticAudioOutput.alloc().init()
    stream = sc.SCStream.alloc().initWithFilter_configuration_delegate_(
        _filter(content, bundle), configuration(), sink)
    serial = dispatch.dispatch_queue_create(b"music-critic.audio", None)
    ok, error = stream.addStreamOutput_type_sampleHandlerQueue_error_(
        sink, sc.SCStreamOutputTypeAudio, serial, None)
    if not ok:
        raise RuntimeError(error_text(error) if error else "无法注册系统音频输出。")
    started = False
    try:
        _wait(stream.startCaptureWithCompletionHandler_, 15)
        started = True
        if sink.failure:
            raise RuntimeError(sink.failure)
        sink.active = True
        yield sink
    finally:
        sink.active = False
        try:
            _wait(stream.stopCaptureWithCompletionHandler_, 5)
        except RuntimeError:
            # A system-initiated stop can already have closed the stream.
            if started and not sink.failure:
                raise
