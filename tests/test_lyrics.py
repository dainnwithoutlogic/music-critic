import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import get_music as music


class LyricsTests(unittest.TestCase):
    def test_offset_and_repeated_line(self):
        result = music.parse_lrc("[offset:+200]\n[00:30.20][00:02.500]重复\n[00:03.00]")
        self.assertEqual(result["lines"], [[2.3, "重复"], [30, "重复"]])

    def test_plain_and_empty(self):
        self.assertEqual(music.parse_lrc("[ar:Artist]\n无时间")["text"], "无时间")
        self.assertEqual(music.parse_lrc("[00:00.00]")["status"], "missing")

    def test_unavailable(self):
        with patch.object(music, "api", side_effect=music.requests.Timeout):
            self.assertEqual(music.lyrics({"id": 1})["status"], "unavailable")

    def test_wrong_duration_skips_lyrics(self):
        with patch.object(sys, "argv", ["get_music", "歌", "--lyrics-only", "--duration", "120"]), \
                patch.object(music, "resolve", return_value={"seconds": 130}), \
                patch.object(music, "lyrics") as get:
            self.assertEqual(music.main()["status"], "version_mismatch")
            get.assert_not_called()

    def test_multiple_artists(self):
        self.assertTrue(music.artist_matches("A / B", {"artists": ["A", "B"]}))
        self.assertFalse(music.artist_matches("A", {"artists": ["AA"]}))

    def test_same_timing_across_albums_is_only_a_lyric_reference(self):
        a = dict(title="曲", artists=["甲"], id=1, seconds=124.0, album="专辑")
        b = dict(a, id=2, album="专辑 Deluxe")
        with patch.object(music, "lyrics", return_value=dict(status="synced", lines=[[2,"词"]])) as get:
            for candidates in ([a, dict(b, seconds=124.1)], [a, dict(b, artists=["乙"])],
                               [a, dict(b, title="曲 Live")], [a, dict(b, album=a["album"])]):
                self.assertIsNone(music.edition_reference(candidates, 124.2))
            self.assertIsNone(music.edition_reference([a,b], None))
            self.assertIsNone(music.edition_reference([a,b], 126.5))
            get.assert_not_called()
            with patch.object(sys, "argv", ["get_music","曲","--artist","甲","--lyrics-only","--duration","124.2"]), \
                    patch.object(music, "resolve", return_value=dict(status="ambiguous", candidates=[a,b])):
                result = music.main()
            self.assertTrue(result["lyrics"]["reference_only"])
            self.assertEqual(result["status"], "ambiguous")
            self.assertNotIn("id", result)
            self.assertNotIn("path", result)
            get.assert_called_once()

    def test_disambiguate_only_with_unique_duration(self):
        songs = [dict(title="文城", artists=["A", "B"], id=1, seconds=208),
                 dict(title="文城", artists=["C", "A"], id=2, seconds=118)]
        detail = dict(name="文城", artists=[{"name": "A"}, {"name": "B"}],
                      id=1, duration=208000, album={"name": "album"})
        with patch.object(music, "search", return_value=songs), \
                patch.object(music, "api", return_value={"songs": [detail]}) as api:
            self.assertEqual(music.resolve("文城", "A", None)["status"], "ambiguous")
            self.assertEqual(music.resolve("文城", "A", None, 180)["status"], "version_mismatch")
            self.assertEqual(music.resolve("文城", "A", None, 208.55)["artists"], ["A", "B"])
            songs[1]["seconds"] = 209
            self.assertEqual(music.resolve("文城", "A", None, 208.55)["status"], "ambiguous")
            api.assert_called_once()
