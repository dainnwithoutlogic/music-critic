"""Synthetic stereo fixtures for local export and single-file playback."""
import base64
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
import wave

import numpy as np

scripts = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(scripts))
sys.path.insert(0, str(scripts / "after_submit"))
from recording import export, join, RATE
import publish


class RecordingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.wav = self.root / "原声 #1.wav"
        self.page = self.root / "local.html"
        self.draft = self.root / "local.md"
        self.draft.write_text("# Artist《Title》\n\n## 编曲\n\n回听 **00:02** 和 00:05。", encoding="utf8")
        self.sound = np.random.default_rng(1729).integers(-5000, 5001, (RATE*8, 2), dtype='<i2')

    def test_resume_matches_samples_and_keeps_both_channels(self):
        pieces = [(0, self.sound[:6*RATE].tobytes()), (3, self.sound[3*RATE+673:].tobytes())]
        info = export(self.wav, 8, pieces)
        self.assertAlmostEqual(info['joins'][0]['offset_ms'], 673000/RATE, places=3)
        with wave.open(str(self.wav)) as saved:
            self.assertEqual(saved.readframes(8*RATE), self.sound.tobytes())
        with self.assertRaises(FileExistsError):
            export(self.wav, 8, pieces)

    def test_reject_gaps_short_takes_wrong_music_and_silence(self):
        first = (0, self.sound[:6*RATE].tobytes())
        for chunks in [[first], [(1, self.sound.tobytes())], [(0, bytes(self.sound.nbytes))],
                       [first, (7, self.sound[7*RATE:].tobytes())],
                       [first, (3, self.sound[::-1][:5*RATE].tobytes())]]:
            with self.assertRaises(ValueError):
                join(chunks, 8)

    def test_embedding_requires_local_audio(self):
        with self.assertRaisesRegex(ValueError, "--audio"):
            publish.render(self.draft, self.page, embed_audio=True)
        self.assertFalse(self.page.exists())

    @unittest.skipUnless(shutil.which('ffmpeg'), '需要 FFmpeg')
    def test_standalone_card_has_decodable_audio_cues_and_no_external_file(self):
        export(self.wav, 8, [(0, self.sound.tobytes())])
        args = dict(audio=self.wav, embed_audio=True, original=True)
        with self.assertRaisesRegex(ValueError, '整曲'):
            publish.render(self.draft, self.page, expect_seconds=239.6, **args)
        self.assertFalse(self.page.exists())
        info = publish.render(self.draft, self.page, expect_seconds=8, **args)
        self.assertEqual((info['audio'],info['cues']), ('embedded', 2))
        html = self.page.read_text(encoding='utf8')
        self.assertIn('media-src data: blob:', html)
        self.assertNotIn(str(self.root), html)
        self.assertNotIn(self.wav.name, html)
        track, = re.findall('src="data:audio/mpeg;base64,([^"]+)"', html)
        mp3 = self.root / "embedded.mp3"
        mp3.write_bytes(base64.b64decode(track, validate=True))
        self.assertAlmostEqual(publish.waveform(mp3)[0], 8, places=2)
