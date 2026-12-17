"""Synthetic PCM and media events only. Does not open an audio device."""
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import listen


def pcm(index):
    return (1000 + index).to_bytes(2, "little") * 100  # 50 ms mono at 2 kHz


def samples(path):
    with wave.open(str(path), "rb") as wav:
        return wav.readframes(wav.getnframes())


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
