"""Native CoreMedia samples with a simulated stream. Never open a capture device."""
from contextlib import nullcontext
import os
from pathlib import Path
import platform
import queue
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import listen

MAC = sys.platform == "darwin" and int(platform.mac_ver()[0].split(".")[0]) >= 13
if MAC:
    import CoreAudio as ca
    import CoreMedia as cm
    import macos_audio as mac


def sample(data, planar=True, start=0, rate=48000):
    flags = ca.kAudioFormatFlagIsPacked | ca.kAudioFormatFlagIsFloat
    if planar:
        flags |= ca.kAudioFormatFlagIsNonInterleaved
    width = 4 if planar else 8
    desc = ca.AudioStreamBasicDescription(rate, ca.kAudioFormatLinearPCM, flags,
                                          width, 1, width, 2, 32, 0)
    status, fmt = cm.CMAudioFormatDescriptionCreate(None, desc, 0, None, 0, None, None, None)
    assert status == 0, status
    src = (data.T if planar else data).astype('<f4').tobytes()
    status, block = cm.CMBlockBufferCreateWithMemoryBlock(
        None, None, len(src), None, None, 0, len(src), cm.kCMBlockBufferAssureMemoryNowFlag, None)
    assert status == 0, status
    if cm.CMBlockBufferReplaceDataBytes(src, block, 0, len(src)):
        raise ValueError("cannot write synthetic PCM")
    status, buf = cm.CMAudioSampleBufferCreateReadyWithPacketDescriptions(
        None, block, fmt, len(data), cm.CMTimeMake(start, rate), None, None)
    assert status == 0, status
    return buf


@unittest.skipUnless(MAC, "macOS 13+")
class MacAudioTests(unittest.TestCase):
    def setUp(self):
        self.sink = mac.MusicCriticAudioOutput.alloc().init()
        self.sink.active = True
        self.data = np.tile([.25, -.5], (480, 1))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.args = SimpleNamespace(probe=False, sound=True, out=Path(folder.name),
                                    wait=2, duration=1.16, chunk=1, bundle_id=None,
                                    title=None, artist=None)

    def push(self, buf):
        self.sink.stream_didOutputSampleBuffer_ofType_(None, buf, mac.sc.SCStreamOutputTypeAudio)

    def test_probe_and_missing_consent_do_not_open_stream(self):
        self.args.sound = False
        with patch.object(mac, "capture") as start, patch.object(listen, "emit") as emit:
            with self.assertRaisesRegex(RuntimeError, "--sound"):
                listen.macos_listen(self.args)
            self.args.probe = True
            self.assertEqual(listen.macos_listen(self.args), 0)
            start.assert_not_called()
            self.assertFalse(emit.call_args.kwargs["microphone"])
            self.assertFalse(emit.call_args.kwargs["screen_output"])
            self.assertFalse(list(self.args.out.iterdir()))

    def test_native_audio_only_configuration(self):
        config = mac.configuration()
        self.assertTrue(config.capturesAudio())
        self.assertTrue(config.excludesCurrentProcessAudio())
        if hasattr(config, "captureMicrophone"):
            self.assertFalse(config.captureMicrophone())
        self.assertEqual((config.sampleRate(), config.channelCount()), (48000, 2))
        self.sink.stream_didOutputSampleBuffer_ofType_(None, None, mac.sc.SCStreamOutputTypeScreen)
        self.assertIsNone(self.sink.failure)
        self.assertTrue(self.sink.blocks.empty())

    def test_media_probe_reports_track_without_recording(self):
        self.args.bundle_id = "com.netease.163music"
        self.args.probe, self.args.sound = True, False
        song = dict(state="Playing", title="选中的歌", artist="乐手", position=27, duration=195)
        with patch.object(listen, "media", return_value=nullcontext(lambda: song)) as status, \
                patch.object(mac, "capture") as capture, patch.object(listen, "emit") as emit:
            self.assertEqual(listen.macos_listen(self.args), 0)
            capture.assert_not_called()
            status.assert_called_once_with(self.args.bundle_id)
            self.assertEqual(emit.call_args.kwargs["mode"], "media")
            for key in song:
                self.assertEqual(emit.call_args.kwargs[key], song[key])

    def test_selected_app_stops_at_detected_duration_and_leaves_next_audio_unread(self):
        self.args.bundle_id = "com.netease.163music"
        self.args.sound, self.args.duration = False, None
        for _ in range(26):
            self.sink.blocks.put(bytes([1, 2]) * (mac.BLOCK_BYTES // 2))
        song = dict(state="Playing", title="第一首", artist="歌手", position=0, duration=1.16)
        with patch.object(listen, "media", return_value=nullcontext(lambda: song)), \
                patch.object(mac, "capture", return_value=nullcontext(self.sink)) as capture, \
                patch.object(listen, "emit") as events:
            self.assertEqual(listen.macos_listen(self.args), 0)
            capture.assert_called_once_with(self.args.bundle_id)
            ready, started, *_, done = events.call_args_list
            self.assertEqual((ready.kwargs["mode"], ready.kwargs["title"]), ("media", "第一首"))
            self.assertEqual((started.kwargs["artist"], started.kwargs["duration"]), ("歌手", 1.16))
            self.assertEqual((done.kwargs["reason"], done.kwargs["seconds"]), ("duration", 1.16))
            self.assertTrue(done.kwargs["duration_match"])
            self.assertEqual(self.sink.blocks.qsize(), 2)
            with wave.open(done.kwargs["path"], "rb") as result:
                self.assertEqual(result.getnframes(), 55680)

    def test_native_sample_to_two_wav_chunks_and_tail(self):
        for i in range(120):
            self.push(sample(self.data, i % 2 == 0, i * 480))
        self.assertIsNone(self.sink.failure)
        self.assertEqual(self.sink.blocks.qsize(), 24)
        ticks = (i * .025 for i in range(100))
        with patch.object(mac, "capture", return_value=nullcontext(self.sink)), \
                patch.object(listen, "emit") as events, \
                patch.object(listen.time, "monotonic", side_effect=ticks):
            self.assertEqual(listen.macos_listen(self.args), 0)
        self.assertEqual([call.args[0] for call in events.call_args_list],
                         ["READY", "STARTED", "CHUNK_READY", "CHUNK_READY", "FINISHED"])
        final = events.call_args.kwargs
        self.assertEqual(final["seconds"], 1.16)
        self.assertEqual(final["coverage"], "check_ends")
        with wave.open(final["path"], "rb") as wav:
            self.assertEqual(wav.getframerate(), 48000)
            self.assertEqual(wav.getnchannels(), 2)
            data = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").reshape(-1, 2)
            np.testing.assert_array_equal(data, np.tile([8192, -16384], (55680, 1)))

    def test_discontinuity_overflow_and_unsupported_rate(self):
        self.push(sample(self.data))
        self.push(sample(self.data, start=48000))
        self.assertIn("时间戳", self.sink.failure)
        with self.assertRaises(ValueError):
            mac.pcm(sample(self.data, rate=44100))
        self.sink.failure = self.sink.next_pts = None
        self.sink.blocks = queue.Queue(maxsize=1)
        self.push(sample(np.tile(self.data, (12, 1))))
        self.assertIn("溢出", self.sink.failure)

    def test_cancel_stop_file_or_parent_lost(self):
        take = listen.Take(self.args.out, self.args, mac.RATE, 2)
        self.assertEqual(listen.consume_macos(self.args, self.sink, take, -1), "cancelled")
        (self.args.out / "stop").touch()
        self.assertEqual(listen.consume_macos(self.args, self.sink, take, os.getppid()), "cancelled")
        self.assertFalse(list(self.args.out.glob("*.wav")))

    def test_missing_target_never_falls_back(self):
        content = MagicMock()
        content.displays.return_value = [object()]
        content.applications.return_value = []
        with self.assertRaisesRegex(RuntimeError, "未找到指定应用"):
            mac._filter(content, "invalid.bundle")

    def test_permission_denied_and_delegate_cleanup(self):
        error = MagicMock()
        error.code.return_value = mac.sc.SCStreamErrorUserDeclined
        with self.assertRaisesRegex(RuntimeError, "未允许"):
            mac._wait(lambda cb: cb(None, error), 1)
        fake = MagicMock()
        fake.SCStreamOutputTypeAudio = mac.sc.SCStreamOutputTypeAudio
        stream = fake.SCStream.alloc.return_value.initWithFilter_configuration_delegate_.return_value
        stream.addStreamOutput_type_sampleHandlerQueue_error_.return_value = (True, None)
        stream.startCaptureWithCompletionHandler_.side_effect = lambda done: done(None)
        stream.stopCaptureWithCompletionHandler_.side_effect = lambda done: done(None)
        get = fake.SCShareableContent.getShareableContentExcludingDesktopWindows_onScreenWindowsOnly_completionHandler_
        get.side_effect = lambda a, b, done: done(object(), None)
        with patch.object(mac, "sc", fake), patch.object(mac, "_filter"), \
                patch.object(mac, "configuration"):
            with self.assertRaisesRegex(ValueError, "early exit"):
                with mac.capture() as sink:
                    self.assertTrue(sink.active)
                    raise ValueError("early exit")
            self.assertFalse(sink.active)
            stream.stopCaptureWithCompletionHandler_.assert_called_once()
            add = stream.addStreamOutput_type_sampleHandlerQueue_error_
            add.assert_called_once()
            self.assertEqual(add.call_args.args[1], mac.sc.SCStreamOutputTypeAudio)
