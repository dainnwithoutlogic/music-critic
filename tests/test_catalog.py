"""Network-free regression tests for NetEase catalog and media boundaries."""
import hashlib
import io
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import get_music as music


SONG = dict(id=3, name="Open Arms", duration=239676, album={"name": "SOS", "id": 100},
            artists=[{"name": "SZA"}, {"name": "Travis Scott"}])


class CatalogTests(unittest.TestCase):
    def test_unreadable_envelope_uses_other_catalog_then_cache(self):
        reply = dict(result={"songs": [None, {}, SONG, SONG]})
        with tempfile.TemporaryDirectory() as folder, patch.object(
                music, "api", side_effect=[{"result": "opaque"}, reply]) as api:
            out = Path(folder)
            self.assertEqual(music.search("Open Arms", out), [music.describe(SONG)])
            self.assertEqual(music.search("open arms", out), [music.describe(SONG)])
            self.assertEqual([call.args[0] for call in api.call_args_list],
                             ["search/get/", "search/get/web"])

    def test_malformed_and_empty_and_blocked(self):
        with patch.object(music, "api", return_value={"result": "opaque"}):
            with self.assertRaisesRegex(ValueError, "单曲链接"):
                music.search_catalog("song")
        with patch.object(music, "api", return_value={"result": {"songCount": 0}}) as call:
            self.assertEqual(music.search_catalog("song"), [])
            call.assert_called_once()
        with patch.object(music, "api", side_effect=music.requests.HTTPError("405")) as call:
            with self.assertRaises(music.requests.HTTPError):
                music.search_catalog("song")
            call.assert_called_once()

    def test_album_selection_rechecks_details_and_never_guesses_edition(self):
        standard = music.describe(SONG)
        deluxe = music.describe(dict(SONG, id=4, album={"name": "Deluxe"}))
        alternate = dict(standard, id=5, album_id=102)
        with patch.object(music, "search", return_value=[standard, deluxe, alternate]), \
                patch.object(music, "api") as call:
            choice = music.resolve("Open Arms", "SZA", None, 239.7, "SOS")
            self.assertEqual(choice["status"], "ambiguous")
            self.assertEqual(choice["candidates"], [standard, alternate])
            call.assert_not_called()
        with patch.object(music, "search", return_value=[standard, deluxe]), \
                patch.object(music, "api", return_value={"songs": [SONG]}):
            result = music.resolve("Open Arms", "SZA", None, album="SOS")
            self.assertEqual(result["id"], 3)
            self.assertEqual(music.resolve(result["url"], "SZA", None,
                                           album="Deluxe")["status"], "version_mismatch")

    def test_full_audio_unavailable_never_downloads_a_trial(self):
        denied = dict(id=3, url="https://example.music.126.net/song", code=403)
        for reply in [{"data": [denied]}, {"data": [dict(id=3, url=None)]},
                      {"data": [dict(denied, code=200, freeTrialInfo={"end": 30})]},
                      {"data": "opaque"}]:
            with self.subTest(reply=reply), patch.object(music, "api", return_value=reply), \
                    patch.object(music.HTTP, "get") as web:
                self.assertEqual(music.download(music.describe(SONG), None)["status"], "needs_playback")
                web.assert_not_called()

    @unittest.skipUnless(shutil.which("ffmpeg"), "需要 FFmpeg")
    def test_duration_includes_last_partial_packet_and_still_rejects_previews(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "stereo.wav"
            with wave.open(str(path), "wb") as f:
                f.setparams((2, 2, 44100, 0, "NONE", ""))
                f.writeframes(bytes([0, 16, 0, 240]) * 55125)
            self.assertEqual(music.verify(path, 1.25), 1.25)
            with self.assertRaisesRegex(ValueError, "时长不符"):
                music.verify(path, 9)

    @unittest.skipUnless(shutil.which("ffmpeg"), "需要 FFmpeg")
    def test_allowed_audio_uses_verified_bytes_only(self):
        buf = io.BytesIO()
        with wave.open(buf, "wb") as f:
            f.setparams((1, 2, 16000, 0, "NONE", ""))
            f.writeframes(bytes([0, 16, 0, 240]) * 8000)
        raw = buf.getvalue()
        track = dict(music.describe(SONG), seconds=1)
        item = dict(id=3, code=200, type="mp3", url="https://example.music.126.net/song",
                    size=len(raw), md5=hashlib.md5(raw).hexdigest())
        response = MagicMock(status_code=200)
        response.iter_content.return_value = [raw[:120], raw[120:]]
        with tempfile.TemporaryDirectory() as folder, patch.object(
                music, "api", return_value={"data": [item]}), patch.object(music.HTTP, "get") as get:
            get.return_value.__enter__.return_value = response
            out = Path(folder)
            item["size"] += 1
            with self.assertRaises(ValueError):
                music.download(track, out)
            self.assertFalse(list(out.iterdir()))
            item["size"] -= 1
            self.assertEqual(music.download(track, out)["audio_seconds"], 1)
            self.assertEqual(music.download(track, out)["source"], "cache")
            self.assertEqual(get.call_count, 2)
