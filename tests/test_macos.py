"""No recording or screen permissions. Exercise the stream with synthesized PCM."""
from pathlib import Path
import io
import shlex
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import finish
import listen
import macos_audio as mac


class MacAudio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.args = SimpleNamespace(sound=False, title=None, artist=None, player="cloudmusic.exe",
                                    probe=False, duration=None, chunk=1, out=self.root, wait=2)

    def test_mac_defaults_to_system_audio_without_windows_player(self):
        with patch.object(sys, "platform", "darwin"), patch.object(mac, "listen_mac") as backend:
            listen.listen(self.args)
            self.assertTrue(self.args.sound)
            backend.assert_called_once_with(self.args, listen.Take, listen.emit)

    def test_mac_refuses_unverifiable_metadata(self):
        self.args.title = "Unknown"
        with patch.object(sys, "platform", "darwin"), patch.object(mac, "listen_mac") as backend:
            with self.assertRaisesRegex(ValueError, "无法核对"):
                listen.listen(self.args)
            backend.assert_not_called()

    def test_probe_does_not_open_stream(self):
        self.args.probe = True
        with patch.object(mac, "build_helper", return_value="helper"), \
                patch.object(mac, "open_stream") as capture, \
                patch.object(mac.subprocess, "run", return_value=SimpleNamespace(stdout="unconfirmed\n")) as run, \
                patch.object(listen, "emit") as emit:
            self.assertEqual(mac.listen_mac(self.args, listen.Take, listen.emit), 0)
            self.assertEqual(run.call_args.args[0], ["helper", "--probe"])
            capture.assert_not_called()
            self.assertEqual(emit.call_args.kwargs["permission"], "unconfirmed")

    def test_fragmented_reads_keep_channel_order_and_flag_truncation(self):
        block = b"\x34\x12\x98\x76" * (mac.BLOCK // 4)
        pieces = [block[:7], block[7:] + block + b"\x00", b""]
        seen = []
        take = SimpleNamespace(folder=self.root, started=None,
                               feed=lambda data, status, t: seen.append(data))
        with patch.object(mac.select, "select", return_value=([1], [], [])), \
                patch.object(mac.os, "read", side_effect=pieces):
            self.assertEqual(mac.consume(SimpleNamespace(fileno=lambda: 1), take, 60), "device_stalled")
        self.assertEqual(seen, [block, block])

    def test_cancel_before_first_block(self):
        (self.root / "stop").touch()
        take = SimpleNamespace(folder=self.root, started=None)
        self.assertEqual(mac.consume(io.BytesIO(), take, 30), "cancelled")

    def test_handoff_keeps_spaces_apostrophes_and_dollar_signs(self):
        draft = self.root / "It's me $HOME 中文.md"
        draft.write_text("一篇原评。", encoding="utf8")
        with patch.object(sys, "platform", "darwin"):
            receipt = finish.handoff(draft, as_is=True)
        command = next(s for s in receipt.splitlines() if "--draft-id" in s)
        self.assertIn(str(draft), shlex.split(command))
        self.assertNotIn("PowerShell", receipt)

    def test_handoff_reuses_the_current_mac_virtual_environment(self):
        with patch.object(sys, "platform", "darwin"), patch.object(sys, "prefix", "env"), \
                patch.object(sys, "executable", "/Music Tools/.venv/bin/python3"):
            self.assertEqual(shlex.split(finish.python_command()), [sys.executable])

    @unittest.skipUnless(sys.platform == "darwin", "requires Apple's SDK")
    def test_native_stereo_conversion_without_permission(self):
        binary = mac.build_helper(self.root)
        subprocess.run([binary, "--self-test"], check=True, timeout=8)
        self.assertEqual(binary, mac.build_helper(self.root))
