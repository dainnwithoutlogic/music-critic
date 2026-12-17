"""System audio only. The ScreenCaptureKit helper writes interleaved PCM to a pipe."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import platform
import select
import subprocess
import tempfile
import time


RATE, CHANNELS = 48000, 2
BLOCK = RATE // 20 * CHANNELS * 2
PERMISSION = (
    "请在系统设置 → 隐私与安全性 → 屏幕与系统音频录制中检查当前终端或 Codex 的权限，"
    "必要时重启应用后重试。不会改用麦克风。"
)


def build_helper(cache=None):
    version = platform.mac_ver()[0]
    if not version or int(version.split(".")[0]) < 13:
        raise RuntimeError("系统声音回录需要 macOS 13 或更高版本。")
    source = Path(__file__).with_name("macos_capture.m")
    cache = cache or Path.home() / "Library" / "Caches" / "music-critic"
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = sha256(source.read_bytes()).hexdigest()[:16] + "-" + platform.machine()
    program = cache / ("capture-" + stamp)
    if not program.exists():
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            target = Path(tmp) / "capture"
            args = ["/usr/bin/xcrun", "clang", "-fobjc-arc", "-fblocks", "-O2",
                    "-mmacosx-version-min=13.0", str(source), "-o", str(target)]
            for name in ("Foundation", "ScreenCaptureKit", "CoreMedia", "CoreGraphics", "AudioToolbox"):
                args.extend(("-framework", name))
            result = subprocess.run(args, capture_output=True, timeout=90)
            if result.returncode != 0:
                raise RuntimeError("请先用 xcode-select --install 安装或更新命令行工具。"
                                   + result.stderr.decode(errors="replace")[-480:])
            target.replace(program)
    return program


@contextmanager
def open_stream(program):
    # Keep diagnostics out of the PCM pipe. Refuse a half-open session on errors.
    with tempfile.TemporaryFile() as errors:
        proc = subprocess.Popen([str(program), "--capture"], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=errors, bufsize=0)
        try:
            if not select.select([proc.stdout], [], [], 90)[0] or proc.stdout.read(1) != b"R":
                errors.seek(0)
                raise RuntimeError(PERMISSION + " " + errors.read(1024).decode(errors="replace"))
            yield proc.stdout
        finally:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            proc.stdout.close()


def consume(stream, take, wait):
    """Reassemble partial pipe reads. Never substitute silence for missing packets."""
    ready = last_data = time.monotonic()
    pending = bytearray()
    while True:
        now = time.monotonic()
        if (take.folder / "stop").exists():
            return "cancelled"
        if take.started is None and now - ready >= wait:
            return "wait_timeout"
        if take.started is not None:
            if now - take.started >= 900:
                return "time_limit"
            if now - last_data >= 7:
                return "device_stalled"
        if not select.select([stream], [], [], .2)[0]:
            continue
        data = os.read(stream.fileno(), BLOCK * 4)
        if not data:
            return "device_stalled"
        last_data = time.monotonic()
        pending.extend(data)
        while len(pending) >= BLOCK:
            reason = take.feed(bytes(pending[:BLOCK]), {"state": "Sound"}, last_data)
            del pending[:BLOCK]
            if reason:
                return reason


def listen_mac(args, take_class, emit):
    if args.bundle_id or (not args.probe and not args.sound) or args.title or args.artist:
        raise ValueError("原生助手仅用于明确选择的整机回录或无应用参数的预检。")
    program = build_helper()
    if args.probe:
        check = subprocess.run([str(program), "--probe"], capture_output=True, text=True,
                               check=True, timeout=8)
        emit("PROBE", player=None, state="Sound", title_available=False, duration=None,
             rate=RATE, channels=CHANNELS, backend="ScreenCaptureKit", permission=check.stdout.strip())
        return 0
    with open_stream(program) as stream:
        args.out.mkdir(parents=True, exist_ok=True)
        folder = Path(tempfile.mkdtemp(prefix="listen-", dir=args.out.resolve()))
        take = take_class(folder, args, RATE, CHANNELS)
        emit("READY", folder=str(folder), wait=args.wait, mode="sound", backend="ScreenCaptureKit")
        try:
            reason = consume(stream, take, args.wait)
        except KeyboardInterrupt:
            reason = "cancelled"
    return take.finish(reason)
