"""One user-started listening session. stdout is a stream of JSON events."""
import argparse
from collections import deque
from contextlib import contextmanager, ExitStack
import json
import os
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


@contextmanager
def media(player):
    """Keep slow WinRT queries off the audio thread. Only read the selected app."""
    if not player:
        yield lambda: {"state": "Sound"}
        return
    command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-File",
               str(Path(__file__).with_name("media.ps1")), "-Player", player,
               "-OwnerId", str(os.getpid())]
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    initialized = threading.Event()
    latest = None

    def read():
        nonlocal latest
        try:
            for line in proc.stdout:
                latest = (time.monotonic(), json.loads(line))
                initialized.set()
        finally:
            initialized.set()

    def snapshot():
        if not latest or proc.poll() is not None or time.monotonic() - latest[0] > 4:
            raise RuntimeError("Windows 媒体状态不可用，已停止。可明确选择 --sound。")
        return latest[1]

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

    @property
    def seconds(self):
        return (self.written + len(self.pending)) / self.bps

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
            # A brief memory-only buffer covers the Windows media status delay.
            self.preroll.append((data, active))
            if not sound:
                if state != "Playing" or not title:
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
                if self.previous_position > 3:
                    return "already_in_progress"
                if (self.expected and info.get("duration") and
                        abs(self.expected - info["duration"]) > 3):
                    return "wrong_duration"
                # A player can say Playing while it is still buffering.
                if not active and not any(mark for _, mark in self.preroll):
                    return
                self.expected = self.expected or info.get("duration") or None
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
            emit("STARTED", title=title, artist=artist, duration=self.expected)
        elif not sound:
            if (title and key(title) != key(self.title)) or (
                    self.artist and artist and key(self.artist) != key(artist)):
                return "track_changed"
            if state in ("Stopped", "Closed", "Missing"):
                return "stopped"
            if state != "Playing":
                if self.expected and self.seconds >= self.expected - .5:
                    return "end_pause"
                if self.paused is None:
                    self.paused = now
                    emit("PAUSED")
                if now - self.paused >= 60:
                    return "pause_timeout"
                return
            if self.paused is not None:
                self.paused = None
                emit("RESUMED")
            self.expected = self.expected or info.get("duration") or None
            position = info.get("position") or 0
            if position > self.seconds + 4 or self.previous_position - position > 4:
                return "seek"
            self.previous_position = position

        self.heard |= bool(active)
        self.quiet = 0 if active else self.quiet + dt
        self.pending.extend(data)
        if not sound and self.quiet >= 20:
            return "audio_lost"
        if self.expected and self.seconds >= self.expected:
            limit = round(self.expected * self.rate) * self.channels * 2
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
        partial = match is False or reason not in ("duration", "track_changed", "stopped",
                                                    "end_pause", "silence")
        emit("FINISHED", reason=reason, seconds=round(self.seconds, 3), chunks=self.number,
             duration_match=match, coverage="partial" if partial else "check_ends",
             path=str(path))
        return 2 if partial else 0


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
        from macos_audio import listen_mac
        if args.title or args.artist or args.player != "cloudmusic.exe":
            raise ValueError("Mac 按声音开始，无法核对播放器身份。请移除 --title、--artist 和 --player 后另行核对。")
        args.sound = True
        return listen_mac(args, Take, emit)
    if sys.platform != "win32":
        raise RuntimeError("系统回录支持 macOS 13+ 和 Windows。也可直接提供本地音频。")
    return listen_windows(args)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", action="store_true", help="只检查设备和媒体状态，不录音")
    parser.add_argument("--out", type=Path, default=Path(".music-critic"))
    parser.add_argument("--player", default="cloudmusic.exe")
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
    try:
        return listen(args)
    except (OSError, RuntimeError, ValueError, ImportError, subprocess.SubprocessError) as exc:
        emit("ERROR", message=str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
