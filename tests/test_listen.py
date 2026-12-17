"""Synthetic PCM and media events only. Does not open an audio device."""
from contextlib import nullcontext
import json
import plistlib
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import listen


def pcm(index):
    return (1000 + index).to_bytes(2, "little") * 100  # 50 ms mono at 2 kHz


def samples(path):
    with wave.open(str(path), "rb") as wav:
        return wav.readframes(wav.getnframes())


class ListeningSource(unittest.TestCase):
    def test_codex_question_includes_three_presets_and_accepts_free_text(self):
        skill = (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf8")
        prompt = skill.split("functions.request_user_input_async", 1)[1]
        question, = json.loads(prompt.split("```json", 1)[1].split("```", 1)[0])["questions"]
        self.assertIn("在哪里听", question["title"])
        self.assertIn("直接输入", question["title"])
        self.assertEqual(question["options"][:2], ["网易云音乐", "QQ 音乐"])
        self.assertIn("网页看视频", question["options"][2])
        self.assertEqual(len(question["options"]), 3)

    def test_selected_app_resolves_locally_and_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def add(name, bundle):
                app = root / (name + ".app") / "Contents"
                app.mkdir(parents=True)
                (app / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": bundle}))
            add("NeteaseMusic", "test.netease")
            add("QQMusic", "test.qq")
            add("My Player", "test.other")
            for choice, expected in [("网易云音乐", "test.netease"), ("QQ 音乐", "test.qq"),
                                     ("qq音乐", "test.qq"), ("My Player", "test.other")]:
                self.assertEqual(listen.mac_app_id(choice, [root]), expected)
            add("QQ音乐", "test.ambiguous")
            for choice in ["QQ 音乐", "网页看视频", "其他", "", "../My Player"]:
                with self.assertRaises(ValueError):
                    listen.mac_app_id(choice, [root])

    def test_only_verified_bundle_reaches_listener(self):
        with patch.object(sys, "platform", "darwin"), patch.object(listen, "listen") as start, \
                patch.object(listen, "mac_app_id") as resolve, patch.object(listen, "emit"), \
                patch.object(sys, "argv", ["listen.py", "--sound", "--app", "QQ 音乐"]):
            resolve.side_effect = ValueError("未找到应用")
            self.assertEqual(listen.main(), 2)
            start.assert_not_called()
            resolve.side_effect = None
            resolve.return_value = "test.qq"
            listen.main()
            self.assertEqual(start.call_args.args[0].bundle_id, "test.qq")


class Listening(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.args = SimpleNamespace(chunk=1, duration=None, sound=False, title=None, artist=None)
        self.take = listen.Take(self.folder, self.args, 2000, 1)
        self.info = dict(state="Playing", title="测试", artist="A", duration=0)
        self.events = []
        stub = patch.object(listen, "emit", side_effect=lambda e, **v: self.events.append((e, v)))
        stub.start()
        self.addCleanup(stub.stop)

    def feed(self, i, data=None, **kwargs):
        return self.take.feed(pcm(i) if data is None else data, self.info | kwargs, i / 20)

    def test_windows_wasapi_uses_player_clock_and_stops_at_duration(self):
        pa = MagicMock(paInt16=8, paContinue=0, paInputOverflow=2)
        device = pa.PyAudio.return_value
        device.get_default_wasapi_loopback.return_value = dict(
            isLoopbackDevice=True, index=7, defaultSampleRate=2000, maxInputChannels=1)
        device.get_default_wasapi_device.return_value = dict(index=2, maxOutputChannels=2)

        def open_stream(**kwargs):
            if kwargs.get("input"):
                self.assertEqual(kwargs["input_device_index"], 7)
                for i in range(8):
                    kwargs["stream_callback"](pcm(i), 100, None, 0)
            return MagicMock()

        device.open.side_effect = open_stream
        states = iter([dict(state="Paused")] + [self.info | dict(duration=.25)] * 7)
        argv = ["listen.py", "--player", "cloudmusic.exe", "--out", str(self.folder)]
        with patch.object(sys, "platform", "win32"), patch.object(sys, "argv", argv), \
                patch.dict(sys.modules, {"pyaudiowpatch": pa}), \
                patch.object(listen, "media", return_value=nullcontext(lambda: next(states))) as media:
            self.assertEqual(listen.main(), 0)
        media.assert_called_once_with("cloudmusic.exe")
        device.terminate.assert_called_once()
        events = dict(self.events)
        self.assertEqual(events["STARTED"]["title"], self.info["title"])
        self.assertEqual(events["FINISHED"]["reason"], "duration")
        self.assertEqual(samples(events["FINISHED"]["path"]), b"".join(map(pcm, range(1, 6))))

    def select_macos_app(self):
        self.args.bundle_id = "com.netease.163music"
        self.take = listen.Take(self.folder, self.args, 2000, 1)
        self.info.update(id="first", position=0, rate=1, duration=224.896)

    def test_app_mid_song_stops_at_remaining_time_and_marks_partial(self):
        self.select_macos_app()
        for i in range(18):
            reason = self.feed(i, position=224 + i / 20)
        started = self.events[0][1]
        self.assertEqual(started["position"], 224)
        self.assertTrue(started["partial_start"])
        self.assertAlmostEqual(started["remaining"], .896)
        self.assertEqual(reason, "duration")
        self.assertEqual(self.take.finish(reason), 2)
        self.assertEqual(self.events[-1][1]["coverage"], "partial")
        self.assertAlmostEqual(self.take.seconds, .896)

    def test_app_same_title_different_track_id_stops_before_new_samples(self):
        self.select_macos_app()
        self.feed(0)
        self.assertEqual(self.feed(1, id="second"), "track_changed")
        self.take.finish("track_changed")
        self.assertEqual(samples(self.folder / "full.wav"), pcm(0))
        self.assertEqual(self.events[-1][1]["coverage"], "partial")

    def test_app_late_duration_pause_resume_and_exact_stop(self):
        self.select_macos_app()
        self.feed(0, duration=None)
        self.feed(1, duration=1.25)
        for i in range(2, 202):
            self.assertIsNone(self.feed(i, state="Paused", duration=1.25))
        for i in range(202, 225):
            reason = self.feed(i, position=(i-200)/20, duration=1.25)
        self.assertEqual(reason, "duration")
        self.assertEqual(self.take.finish(reason), 0)
        self.assertEqual([k for k, _ in self.events[:4]], ["STARTED", "DURATION", "PAUSED", "RESUMED"])
        self.assertEqual(self.take.seconds, 1.25)
        self.assertEqual(samples(self.folder / "full.wav"),
                         pcm(0) + pcm(1) + b"".join(map(pcm, range(202, 225))))

    def test_app_rejects_blind_capture_when_now_playing_is_missing(self):
        self.select_macos_app()
        for i in range(21):
            reason = self.feed(i, state="Missing", title="", artist="")
        self.assertEqual(reason, "media_unavailable")
        self.assertEqual(self.take.finish(reason), 2)
        self.assertFalse(list(self.folder.iterdir()))

    def test_app_paused_without_audio_callbacks_can_still_detect_a_track_change(self):
        self.select_macos_app()
        self.feed(0)
        self.assertIsNone(self.take.update_media(self.info | {"state": "Paused"}, 1))
        self.assertEqual(self.take.update_media(self.info | {"title": "另一首"}, 11), "track_changed")
        self.assertEqual(self.take.seconds, .05)

    def test_live_chunks_pause_and_exact_tail(self):
        self.take.expected = 2.123
        for i in range(20):
            self.assertIsNone(self.feed(i))
        self.assertEqual(samples(self.folder / "chunk_001.wav"), b"".join(map(pcm, range(20))))
        self.assertFalse((self.folder / "full.wav").exists())
        for i in range(20, 60):
            self.feed(i, state="Paused")
        for i in range(60, 83):
            reason = self.feed(i)
        self.assertEqual(reason, "duration")
        self.assertEqual(self.take.finish(reason), 0)
        expected = b"".join(map(pcm, [*range(20), *range(60, 83)]))[:8492]
        self.assertEqual(samples(self.folder / "full.wav"), expected)
        parts = sorted(self.folder.glob("chunk_*.wav"))
        self.assertEqual(len(parts), 3)
        self.assertEqual(b"".join(map(samples, parts)), expected)
        self.assertEqual([e for e, _ in self.events],
                         ["STARTED", "CHUNK_READY", "PAUSED", "RESUMED",
                          "CHUNK_READY", "CHUNK_READY", "FINISHED"])

    def test_delayed_media_signal_and_change(self):
        for i in range(6):
            self.feed(i, state="Paused")
        self.feed(6)
        reason = self.feed(7, title="另一首")
        self.assertEqual(reason, "track_changed")
        self.take.finish(reason)
        self.assertEqual(samples(self.folder / "full.wav"), b"".join(map(pcm, range(7))))
        self.assertIsNone(self.events[-1][1]["duration_match"])

    def test_no_music_no_file(self):
        for i in range(60):
            self.feed(i, bytes(200))
        self.assertEqual(self.take.finish("wait_timeout"), 2)
        self.assertFalse(list(self.folder.iterdir()))

    def test_wrong_track_and_mid_song(self):
        self.assertEqual(self.feed(0, position=30), "already_in_progress")
        self.take.expected = 160
        self.assertEqual(self.feed(1, duration=100), "wrong_duration")
        self.args.artist = "B"
        for i in range(2, 24):
            reason = self.feed(i)
        self.assertEqual(reason, "wrong_track")
        self.assertFalse(list(self.folder.iterdir()))

    def test_early_change_and_cancel_are_partial(self):
        self.take.expected = 120
        self.feed(0)
        self.assertEqual(self.feed(1, position=81), "seek")
        self.assertEqual(self.take.finish("cancelled"), 2)
        self.assertEqual(self.events[-1][1]["coverage"], "partial")

    def test_sound_trigger_ignores_click_and_stops_on_silence(self):
        self.args.sound = True
        self.feed(0)
        for i in range(1, 25):
            self.feed(i, bytes(200))
        self.assertIsNone(self.take.started)
        for i in range(25, 70):
            self.feed(i)
        for i in range(70, 210):
            reason = self.feed(i, bytes(200))
            if reason:
                break
        self.assertEqual(reason, "silence")
        self.take.finish(reason)
        self.assertAlmostEqual(self.take.seconds, 2.8, delta=.06)
        self.assertNotIn(pcm(0), samples(self.folder / "full.wav"))

    def test_pause_timeout(self):
        self.feed(0)
        self.feed(1, state="Paused")
        self.assertEqual(self.feed(1202, state="Paused"), "pause_timeout")


if __name__ == "__main__":
    unittest.main()
