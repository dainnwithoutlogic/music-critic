"""One user-started listening session. stdout is a stream of JSON events."""
import argparse
from collections import deque
from contextlib import contextmanager, ExitStack
import json
import os
import platform
import plistlib
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import wave

import numpy as np


def emit(event, **values):
    print(json.dumps(dict(event=event, **values), ensure_ascii=False), flush=True)


def key(text):
    return "".join(unicodedata.normalize("NFKC", text or "").casefold().split())


def mac_app_id(name, folders=None):
    """Resolve a submitted desktop choice locally without opening an app or audio stream."""
    names = {key(name).removesuffix(".app")}
    for aliases in ({"网易云音乐", "网易云", "neteasemusic"}, {"qq音乐", "qqmusic"},
                    {"applemusic", "音乐", "music"}):
        if names & aliases:
            names = aliases
            break
    if folders is None:
        folders = (Path("/Applications"), Path.home() / "Applications", Path("/System/Applications"))
    matches = set()
    for folder in folders:
        for app in folder.glob("*.app"):
            if key(app.stem) not in names:
                continue
            with (app / "Contents/Info.plist").open("rb") as stream:
                bundle = plistlib.load(stream).get("CFBundleIdentifier")
            if isinstance(bundle, str) and bundle.strip():
                matches.add(bundle.strip())
    if len(matches) != 1:
        raise ValueError(f"无法唯一定位「{name}」客户端，请核对应用名称或选择网页。未启动回录。")
    return matches.pop()


@contextmanager
def media(player):
    """Poll the selected player in a child, independent of the audio callbacks."""
    if not player:
        yield lambda: {"state": "Sound"}
        return
    mac = sys.platform == "darwin"
    if mac:
        command = ["/usr/bin/osascript", "-l", "JavaScript",
                   str(Path(__file__).with_name("media_macos.js")), player, str(os.getpid())]
    else:
        command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File",
                   str(Path(__file__).with_name("media.ps1")), "-Player", player,
                   "-OwnerId", str(os.getpid())]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=0 if mac else subprocess.CREATE_NO_WINDOW)
    initialized = threading.Event()
    latest = None

    def read():
        nonlocal latest
        try:
            for line in proc.stdout:
                item = json.loads(line)
                if mac and item.get("bundle") != player:
                    item = {"state": "Missing"}
                latest = (time.monotonic(), item)
                initialized.set()
        except (ValueError, OSError, AttributeError):
            latest = None
        finally:
            initialized.set()

    def snapshot():
        sample = latest
        if not sample or proc.poll() is not None or time.monotonic() - sample[0] > (1.5 if mac else 4):
            raise RuntimeError("播放器状态不可用，已停止。请检查系统的「正在播放」信息。")
        return sample[1]

    thread = threading.Thread(target=read, daemon=True)
    thread.start()
    try:
        initialized.wait(7)
        yield snapshot
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(timeout=4)
        thread.join(timeout=1)
        proc.stdout.close()


class Take:
    """Consume 50 ms PCM blocks. Never reopen the device at clip boundaries."""
    def __init__(self, folder, args, rate, channels):
        self.folder, self.args = folder, args
        self.rate, self.channels = rate, channels
        self.bps = rate * channels * 2
        self.size = args.chunk * self.bps
        self.expected = args.duration
        self.pending = bytearray()
        self.preroll = deque(maxlen=20)
        self.started = self.paused = self.loud = self.mismatch = None
        self.title = self.artist = ""
        self.written = self.number = self.quiet = 0
        self.heard = False
        self.previous_position = 0
        self.app_clock = bool(getattr(args, "bundle_id", None) and not args.sound)
        self.offset = 0
        self.track_id = None

    @property
    def seconds(self):
        return (self.written + len(self.pending)) / self.bps

    @property
    def limit(self):
        return max(0, self.expected - self.offset) if self.expected else None

    def update_media(self, info, now):
        """Observe transport changes even when a paused player supplies no PCM."""
        state = info["state"]
        title, artist = info.get("title"), info.get("artist")
        if ((self.track_id and info.get("id") and self.track_id != info["id"]) or
                (title and key(title) != key(self.title)) or
                (self.artist and artist and key(self.artist) != key(artist))):
            return "track_changed"
        if state in ("Stopped", "Closed", "Missing", "Ad"):
            return "media_unavailable" if self.app_clock and state == "Missing" else "stopped"
        if not self.expected and info.get("duration"):
            self.expected = info["duration"]
            if self.app_clock:
                emit("DURATION", duration=self.expected, remaining=max(0, self.limit - self.seconds))
        if state != "Playing":
            if self.expected and self.seconds >= self.limit - .5:
                return "end_pause"
            if self.paused is None:
                self.paused = now
                emit("PAUSED")
            return "pause_timeout" if now - self.paused >= 60 else None
        if self.paused is not None:
            self.paused = None
            emit("RESUMED")
        if self.app_clock and info.get("rate", 1) != 1:
            return "speed_changed"
        position = info.get("position")
        if position is not None:
            if position > self.offset + self.seconds + 4 or self.previous_position - position > 4:
                return "seek"
            self.previous_position = position

    def publish(self, count):
        self.number += 1
        path = self.folder / f"chunk_{self.number:03d}.wav"
        tmp = path.with_suffix(".part")
        with wave.open(str(tmp), "wb") as wav:
            wav.setparams((self.channels, 2, self.rate, 0, "NONE", ""))
            wav.writeframes(self.pending[:count])
        tmp.replace(path)
        del self.pending[:count]
        start = self.written / self.bps
        self.written += count
        emit("CHUNK_READY", index=self.number, start=round(start, 3),
             end=round(self.written / self.bps, 3), path=str(path))

    def feed(self, data, info, now):
        sound = self.args.sound
        state = info["state"]
        title, artist = info.get("title") or "", info.get("artist") or ""
        active = np.max(np.abs(np.frombuffer(data, dtype="<i2").astype(np.int32))) >= 48
        dt = len(data) / self.bps
        if self.started is None:
            # A brief memory-only buffer covers delayed player notifications.
            if state == "Ad":
                self.preroll.clear()
                return
            self.preroll.append((data, active))
            if not sound:
                if state != "Playing" or not title:
                    if self.app_clock and active and state == "Missing":
                        if self.loud is None:
                            self.loud = now
                        if now - self.loud >= 1:
                            return "media_unavailable"
                    else:
                        self.loud = None
                    self.mismatch = None
                    return
                if ((self.args.title and key(title) != key(self.args.title)) or
                        (self.args.artist and key(self.args.artist) not in key(artist))):
                    self.preroll.clear()
                    if self.mismatch is None:
                        self.mismatch = now
                    if now - self.mismatch > 1:
                        return "wrong_track"
                    return
                self.previous_position = info.get("position") or 0
                if not self.app_clock and self.previous_position > 3:
                    return "already_in_progress"
                if self.app_clock and info.get("rate", 1) != 1:
                    return "speed_changed"
                if (self.expected and info.get("duration") and
                        abs(self.expected - info["duration"]) > 3):
                    return "wrong_duration"
                # A player can say Playing while it is still buffering.
                if not active and not any(mark for _, mark in self.preroll):
                    return
                if info.get("duration") and (self.app_clock or not self.expected):
                    self.expected = info["duration"]
                if self.app_clock and self.expected and self.previous_position >= self.expected:
                    return "already_at_end"
                self.track_id = info.get("id")
            else:
                if not active:
                    self.loud = None
                    return
                if self.loud is None:
                    self.loud = now
                if now - self.loud < .25:
                    return
            self.started, self.title, self.artist = now, title, artist
            # Keep the first audible block and one preceding block, including attack.
            self.preroll.pop()
            while len(self.preroll) > 1 and not self.preroll[0][1] and not self.preroll[1][1]:
                self.preroll.popleft()
            self.pending.extend(b"".join(block for block, _ in self.preroll))
            self.heard = any(mark for _, mark in self.preroll)
            self.preroll.clear()
            details = {}
            if self.app_clock:
                # Account for the audible attack retained while waiting for metadata.
                position = max(0, self.previous_position - self.seconds)
                self.offset = position if position > .5 else 0
                details = dict(position=self.offset, remaining=self.limit,
                               partial_start=self.offset > 0)
            emit("STARTED", title=title, artist=artist, duration=self.expected, **details)
        elif not sound:
            reason = self.update_media(info, now)
            if reason or self.paused is not None:
                return reason

        self.heard |= bool(active)
        self.quiet = 0 if active else self.quiet + dt
        self.pending.extend(data)
        if not sound and self.quiet >= 20:
            return "audio_lost"
        if self.expected and self.seconds >= self.limit:
            limit = round(self.limit * self.rate) * self.channels * 2
            del self.pending[max(0, limit - self.written):]
            return "duration"
        if sound and self.quiet >= 6:
            del self.pending[-int(5.5 * self.bps):]
            return "silence"
        # Keep possible trailing silence unpublished until audio resumes.
        while len(self.pending) >= self.size + (round(self.quiet * self.bps) if sound else 0):
            self.publish(self.size)

    def finish(self, reason):
        if not self.heard:
            emit("STOPPED", reason="no_audio" if self.started is not None else reason)
            return 2
        while self.pending:
            self.publish(min(self.size, len(self.pending)))
        path = self.folder / "full.wav"
        with wave.open(str(path.with_suffix(".part")), "wb") as full:
            full.setparams((self.channels, 2, self.rate, 0, "NONE", ""))
            for i in range(1, self.number + 1):
                with wave.open(str(self.folder / f"chunk_{i:03d}.wav"), "rb") as part:
                    full.writeframesraw(part.readframes(part.getnframes()))
        path.with_suffix(".part").replace(path)
        match = (abs(self.seconds - self.expected) <= min(2, self.expected * .03)
                 if self.expected else None)
        partial = (self.offset > 0 or match is False or (self.app_clock and not self.expected)
                   or reason not in ("duration", "track_changed", "stopped", "end_pause", "silence"))
        emit("FINISHED", reason=reason, seconds=round(self.seconds, 3), chunks=self.number,
             duration_match=match, coverage="partial" if partial else "check_ends",
             path=str(path))
        return 2 if partial else 0


def consume_macos(args, sink, take, owner, status=None):
    """Bound the session even if the device stops issuing callbacks."""
    start = last = time.monotonic()
    while True:
        if (take.folder / "stop").exists() or os.getppid() != owner:
            return "cancelled"
        if sink.failure:
            raise RuntimeError(sink.failure)
        now = time.monotonic()
        if take.started is None and now - start >= args.wait:
            return "wait_timeout"
        if take.started is not None and now - take.started >= 900:
            return "time_limit"
        try:
            block = sink.blocks.get(timeout=.1)
        except queue.Empty:
            if take.started is not None:
                if status:
                    reason = take.update_media(status(), now)
                    if reason:
                        return reason
                    if take.paused is not None:
                        last = now
                if now - last >= 6:
                    return "device_stalled"
            continue
        last = time.monotonic()
        reason = take.feed(block, status() if status else {"state": "Sound"}, last)
        if reason:
            return reason


def macos_listen(args):
    if not args.probe and not args.sound and not args.bundle_id:
        raise RuntimeError("请先指定要一起听的应用 --app。整机回录需要明确同意并使用 --sound。")
    if int(platform.mac_ver()[0].split(".")[0]) < 13:
        raise RuntimeError("系统音频回录需要 macOS 13 或更新版本。")
    try:
        import macos_audio as mac
    except ModuleNotFoundError as exc:
        if exc.name not in {"macos_audio", "CoreAudio", "CoreMedia", "dispatch", "Foundation",
                            "objc", "Quartz", "ScreenCaptureKit"}:
            raise
        if args.bundle_id:
            raise RuntimeError("指定应用回录需要 PyObjC，请按 requirements.txt 安装依赖。") from exc
        # The native helper cannot isolate a player. Only an explicit system
        # recording or the device-only probe can reach this branch.
        from macos_system import listen_mac
        return listen_mac(args, Take, emit)
    player = args.bundle_id if not args.sound else None
    mode = "media" if player else "sound"

    def metadata(info):
        return {field: info.get(field) for field in ("state", "title", "artist", "duration", "position")}

    owner = os.getppid()
    try:
        with ExitStack() as stack:
            status = stack.enter_context(media(player)) if player else None
            # Validate the helper before opening an audio stream. Permission
            # prompts can take time, so READY must read a fresh snapshot.
            first = metadata(status()) if status else {}
            if args.probe:
                probe = mac.probe()
                if player:
                    probe.update(mode=mode, requires="--app", **first)
                emit("PROBE", bundle_id=args.bundle_id, **probe)
                return 0
            sink = stack.enter_context(mac.capture(args.bundle_id))
            args.out.mkdir(parents=True, exist_ok=True)
            folder = Path(tempfile.mkdtemp(prefix="listen-", dir=args.out.resolve()))
            take = Take(folder, args, mac.RATE, mac.CHANNELS)
            ready = metadata(status()) if status else {}
            ready["duration"] = ready.get("duration") or args.duration
            emit("READY", folder=str(folder), wait=args.wait, mode=mode,
                 backend="ScreenCaptureKit", bundle_id=args.bundle_id, **ready)
            reason = consume_macos(args, sink, take, owner, status)
    except KeyboardInterrupt:
        reason = "cancelled"
    if reason == "cancelled":
        emit("STOPPED", reason=reason)
        return 2
    return take.finish(reason)


def listen_windows(args):
    import pyaudiowpatch as pa

    with ExitStack() as stack:
        status = stack.enter_context(media(None if args.sound else args.player))
        audio = pa.PyAudio()
        stack.callback(audio.terminate)
        source = audio.get_default_wasapi_loopback()
        if not source.get("isLoopbackDevice"):
            raise RuntimeError("无系统回录设备，不使用麦克风。")
        rate = int(source["defaultSampleRate"])
        sink = audio.get_default_wasapi_device(d_out=True)
        channels = min(2, int(source["maxInputChannels"]), int(sink["maxOutputChannels"]))
        initial = status()
        if args.probe:
            emit("PROBE", player=args.player if not args.sound else None, state=initial["state"],
                 title_available=bool(initial.get("title")), duration=initial.get("duration"),
                 rate=rate, channels=channels)
            return 0
        if initial["state"] == "Playing":
            raise RuntimeError("播放器已经在播放，请先暂停并定位到曲首。")
        if initial["state"] == "Missing":
            raise RuntimeError("未找到目标媒体会话，请打开播放器并选曲，或明确选择 --sound。")
        events = queue.Queue(maxsize=120)
        overflow = threading.Event()

        def capture(block, frames, timing, flags):
            try:
                events.put_nowait((block, flags))
            except queue.Full:
                overflow.set()
            return None, pa.paContinue

        def silence(block, frames, timing, flags):
            # A silent render stream keeps the loopback clock alive between songs.
            return bytes(frames * channels * 2), pa.paContinue

        fmt = dict(format=pa.paInt16, rate=rate, channels=channels, frames_per_buffer=rate // 20)
        stack.callback(audio.open(**fmt, output=True, output_device_index=sink["index"],
                                  stream_callback=silence).close)
        stack.callback(audio.open(**fmt, input=True, input_device_index=source["index"],
                                  stream_callback=capture).close)
        try:
            events.get(timeout=4)
        except queue.Empty:
            raise RuntimeError("系统回录没有返回音频帧。")
        args.out.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="listen-", dir=args.out.resolve()))
        take = Take(folder, args, rate, channels)
        start = time.monotonic()
        emit("READY", folder=str(folder), wait=args.wait, mode="sound" if args.sound else "media")
        reason = None
        try:
            while not reason:
                if (folder / "stop").exists():
                    reason = "cancelled"
                    break
                block, flags = events.get(timeout=3)
                now = time.monotonic()
                if overflow.is_set() or flags & pa.paInputOverflow:
                    reason = "overflow"
                elif take.started is None and now - start >= args.wait:
                    reason = "wait_timeout"
                elif take.started is not None and now - take.started >= 900:
                    reason = "time_limit"
                else:
                    reason = take.feed(block, status(), now)
        except KeyboardInterrupt:
            reason = "cancelled"
        except queue.Empty:
            reason = "device_stalled"
        except RuntimeError:
            reason = "media_unavailable"
    return take.finish(reason)


def listen(args):
    if sys.platform == "darwin":
        return macos_listen(args)
    if sys.platform != "win32":
        raise RuntimeError("系统回录支持 macOS 13+ 和 Windows。也可直接提供本地音频。")
    return listen_windows(args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help="只检查设备和媒体状态，不录音")
    parser.add_argument("--out", type=Path, default=Path(".music-critic"))
    parser.add_argument("--player", help="Windows 媒体播放器进程，默认 cloudmusic.exe")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--bundle-id", help="macOS 只接收指定应用的声音及正在播放信息")
    source.add_argument("--app", help="macOS 按客户端名定位应用，默认读取曲目、进度和时长")
    parser.add_argument("--title")
    parser.add_argument("--artist")
    parser.add_argument("--duration", type=float, help="已知曲长（秒）")
    parser.add_argument("--chunk", type=int, default=30)
    parser.add_argument("--wait", type=int, default=120)
    parser.add_argument("--sound", action="store_true", help="无媒体状态时按声音触发，无法确认歌名")
    args = parser.parse_args()
    if args.duration is not None and not 0 < args.duration <= 900:
        parser.error("--duration must be in (0, 900]")
    if not 1 <= args.chunk <= 60 or not 1 <= args.wait <= 600:
        parser.error("--chunk must be 1..60, --wait must be 1..600")
    if args.sound and (args.title or args.artist):
        parser.error("--sound cannot validate --title or --artist")
    if args.bundle_id is not None and (sys.platform != "darwin" or not args.bundle_id.strip()):
        parser.error("--bundle-id requires macOS and a non-empty bundle ID")
    if args.app is not None and (sys.platform != "darwin" or not args.app.strip()):
        parser.error("--app requires macOS and a non-empty app name")
    if sys.platform == "darwin" and args.player is not None:
        parser.error("--player is Windows-only; use --app or --bundle-id on macOS")
    args.player = args.player or "cloudmusic.exe"
    try:
        if args.app is not None:
            args.bundle_id = mac_app_id(args.app)
        return listen(args)
    except (OSError, RuntimeError, ValueError, ImportError, subprocess.SubprocessError) as exc:
        emit("ERROR", message=str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
