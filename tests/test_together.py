"""Offline bridge tests. Simulate player events without recording or network access."""
import json
import base64
import io
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import wave


@unittest.skipUnless(shutil.which("node"), "Node.js required for the REPL bridge")
class BridgeTests(unittest.TestCase):
    def test_tool_prefers_only_the_native_virtual_environment(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "scripts").mkdir()
            shutil.copy(Path(__file__).resolve().parents[1] / "scripts/together.mjs", root / "scripts")
            for subpath in ("bin/python", "Scripts/python.exe", "bin/ffmpeg"):
                stub = root / ".venv" / subpath
                stub.parent.mkdir(parents=True, exist_ok=True)
                stub.touch()
            code = """
import {tool,pythonCommand} from './scripts/together.mjs';
process.env.MUSIC_CRITIC_PYTHON = 'explicit-python';
if (tool('python') !== 'explicit-python' || pythonCommand() !== 'explicit-python') throw Error('override');
delete process.env.MUSIC_CRITIC_PYTHON;
for (const platform of ['darwin', 'win32']) {
  Object.defineProperty(process, 'platform', {value:platform, configurable:true});
  console.log(JSON.stringify([tool('python'), tool('ffmpeg')]));
}
"""
            result = subprocess.run(["node", "--input-type=module", "-e", code], cwd=root,
                                    capture_output=True, encoding="utf8", timeout=15, check=True)
            mac, win = map(json.loads, result.stdout.splitlines())
            self.assertEqual(Path(mac[0]), root.resolve() / ".venv/bin/python")
            self.assertEqual(Path(mac[1]), root.resolve() / ".venv/bin/ffmpeg")
            self.assertEqual(Path(win[0]), root.resolve() / ".venv/Scripts/python.exe")
            self.assertEqual(win[1], "ffmpeg")

    def run_session(self, mode, reason="track_changed", coverage="check_ends"):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            shutil.copy(Path(__file__).resolve().parents[1] / "scripts/together.mjs", root)
            events = [dict(event="STARTED", title="Song", artist="A", duration=None)]
            for i in range(7):
                events.append(dict(event="CHUNK_READY", index=i+1, start=i*30,
                                   end=min((i+1)*30, 208.55), path="listen.py"))
            events.append(dict(event="FINISHED", seconds=208.55, reason=reason, coverage=coverage))
            (root / "listen.py").write_text(
                "import json\nfor event in " + repr(events) + ": print(json.dumps(event))\n",
                encoding="utf8")
            (root / "get_music.py").write_text("""
import json, sys
from pathlib import Path
mode = Path("mode").read_text()
with open("calls", "a") as log:
    print(json.dumps(sys.argv), file=log)
if mode == 'missing':
    raise ModuleNotFoundError("No module named 'requests'")
if "--duration" not in sys.argv:
    if mode == "failed":
        sys.exit(1)
    print(json.dumps({"status": "ambiguous"}))
    sys.exit(2)
print(json.dumps(dict(id=1, artists=["A", "B"], seconds=208.06,
    lyrics=dict(status="synced", lines=[[0, "intro"], [105.09, "B:"], [207, "end"]]))))
""", encoding="utf8")
            (root / "mode").write_text(mode)
            (root / "run.mjs").write_text("""
import {listen} from './together.mjs';
const session = listen([], process.cwd(), {lyrics:true});
const repl = {emitAudio() {}, write(event) {
  console.log(typeof event === 'string' ? event : JSON.stringify(event));
}};
for (let i=0; i<9; i++) await session.next(repl);
""", encoding="utf8")
            result = subprocess.run(["node", "run.mjs"], cwd=root, capture_output=True,
                                    encoding="utf8", timeout=30, check=True)
            calls = [json.loads(s) for s in (root / "calls").read_text().splitlines()]
            return calls, json.loads(result.stdout.splitlines()[-1])["lyrics"]

    def test_end_lookup_recovers_when_first_query_fails_or_is_ambiguous(self):
        for mode in ("failed", "ambiguous"):
            with self.subTest(mode=mode):
                calls, sheet = self.run_session(mode)
                self.assertEqual(len(calls), 2)
                self.assertEqual(calls[1][calls[1].index("--duration")+1], "208.55")
                self.assertEqual(sheet["artists"], ["A", "B"])
                self.assertEqual(sheet["total"], 3)
                self.assertEqual(sheet["lines"][1], [105.09, "B:"])

    def test_partial_capture_does_not_select_a_version(self):
        calls, sheet = self.run_session("ambiguous", "stopped", "partial")
        self.assertEqual(len(calls), 1)
        self.assertEqual(sheet["status"], "ambiguous")

    def test_failure_keeps_the_cause_without_a_traceback(self):
        calls, sheet = self.run_session("missing")
        self.assertEqual(len(calls), 2)
        self.assertEqual(sheet["reason"], "missing_module:requests")
        self.assertEqual(sheet["exit"], 1)
        self.assertNotIn("Traceback", str(sheet))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
    def test_relisten_exact_range_and_tail_across_boundary(self):
        script = (Path(__file__).resolve().parents[1] / "scripts" / "together.mjs").as_uri()
        js = """
import {hear} from '%s';
const repl = {write: v => console.log(JSON.stringify(v)), emitAudio: a => console.log(a)};
await hear(repl, 'demo.wav', 29.98, 30.02);
await hear(repl, 'demo.wav', 30.02, 36);
for (const [start,end] of [[31,32],[-1,1],[2,2],[0,49]]) {
  let failed = false;
  try { await hear(repl, 'demo.wav', start, end) } catch { failed = true }
  if (!failed) throw Error('missing range error');
}
""" % script
        with tempfile.TemporaryDirectory() as root:
            with wave.open(str(Path(root)/"demo.wav"), "wb") as out:
                out.setparams((2, 2, 44100, 0, "NONE", ""))
                out.writeframes(b"\x10\x00"*2*44100*30 + b"\x20\x00"*2*4410)
            result = subprocess.run(["node","--input-type=module","-e",js], cwd=root,
                                    capture_output=True, text=True, check=True, timeout=30)
        meta, wav, tail, _ = result.stdout.splitlines()
        self.assertEqual(json.loads(meta), dict(start=29.98, end=30.02, nearMono=True))
        self.assertEqual(json.loads(tail)["end"],30.1)
        with wave.open(io.BytesIO(base64.b64decode(wav.split(",")[1]))) as audio:
            self.assertEqual(audio.getnframes(),1764)
            self.assertEqual(audio.readframes(1764), b"\x10\x00"*1764 + b"\x20\x00"*1764)
