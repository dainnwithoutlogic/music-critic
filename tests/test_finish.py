"""Exercise the editor handoff and verify that only the approved text is published."""

from hashlib import sha256
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import finish

PUBLISH = SCRIPTS / "after_submit" / "publish.py"
SONG_TOPICS = (
    "风格与审美", "旋律与和声", "编曲与音色", "节奏与律动", "人声与演绎",
    "歌词与叙事", "混音与空间", "结构与情绪", "综合评价",
)


class FinishTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / "O'Brien 词与曲-初稿.md"
        self.draft = self.root / "O'Brien 词与曲.md"
        self.out = self.draft.with_suffix(".html")

    def run_step(self, script, *arguments, ok=True):
        p = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / script), *map(str, arguments)],
            cwd=self.root,
            capture_output=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(p.returncode, 0 if ok else 2, p.stderr)
        return p.stdout if ok else p.stderr

    def assert_quoted_path(self, path, result):
        quoted = ("'" + str(path).replace("'", "''") + "'" if sys.platform == "win32"
                  else shlex.quote(str(path)))
        self.assertIn(quoted, result)

    def test_delivery_escapes_paths_for_the_host_shell(self):
        with patch.object(sys, "platform", "darwin"):
            reply = finish.delivery(self.draft, "abcd", original=True)
            command = reply.split("```sh\n", 1)[1].splitlines()[0]
            self.assertEqual(shlex.split(command), [
                sys.executable if sys.prefix != sys.base_prefix else "python3",
                "-B", "-X", "utf8", str(PUBLISH), str(self.draft),
                "--draft-id", "abcd", "--original"])
        with patch.object(sys, "platform", "win32"):
            reply = finish.delivery(r"C:\My Songs\O'Brien 词与曲.md", "abcd")
            self.assertIn("```powershell\n", reply)
            self.assertIn(r"'C:\My Songs\O''Brien 词与曲.md' --draft-id abcd", reply)

    def begin(self):
        self.source.write_bytes(
            "# 沐《薄雾》\r\n\r\n一段导语。\r\n\r\n## 旋律与和声\r\n\r\n"
            "0:01 的收尾很轻。\r\n\r\n中段的转折有些仓促。\r\n\r\n"
            "## 审美评价\r\n\r\n想起了那段和声。\r\n".encode("utf-8-sig")
        )
        result = self.run_step("finish.py", self.source)
        self.assertNotRegex(
            result, r"(?i)HTML|卡片|评分|--score|--cue|publish\.py|--draft-id|delivery\.md"
        )
        self.assert_quoted_path(self.source, result)
        self.assert_quoted_path(self.draft, result)
        self.assertFalse(self.draft.exists())
        self.assertFalse(self.out.exists())
        return re.search(r"--source-id ([0-9a-f]{16})\b", result)[1]

    def end(self, source_id, path=None, ok=True):
        return self.run_step(
            "finish.py", self.source, "--source-id", source_id, "--final", path or self.draft, ok=ok
        )

    def submit(self):
        source_id = self.begin()
        original = self.source.read_bytes()
        self.draft.write_bytes(original.replace("一段导语".encode(), "旋律短，和声却一直延伸".encode()))
        result = self.end(source_id)
        self.assertEqual(self.source.read_bytes(), original)
        self.assert_quoted_path(self.draft, result)
        self.assertNotIn("-初稿.md", result)
        self.assertNotIn("中段的转折", result)
        self.assertIn(str(PUBLISH), result)
        self.assertFalse(self.out.exists())
        return re.search(r"--draft-id ([0-9a-f]{16})\b", result)[1]

    def test_no_draft_no_instructions(self):
        early = [self.run_step("finish.py", "--help"), self.run_step("finish.py", ok=False)]
        for data in [b"", b"\xef\xbb\xbf  \r\n", b"\xff"]:
            self.draft.write_bytes(data)
            early.append(self.run_step("finish.py", self.draft, ok=False))
        wrong_file = self.root / "x.txt"
        wrong_file.write_text("not a submission")
        early.append(self.run_step("finish.py", wrong_file, ok=False))
        for result in early:
            self.assertNotRegex(result, r"HTML|卡片|评分|--score|--cue|publish\.py|--draft-id")
        self.assertFalse(self.out.exists())

    def test_publication_only_uses_the_edited_document(self):
        draft_id = self.submit()
        original = self.draft.read_bytes()
        audio = self.root / "本地 #1.wav"
        with wave.open(str(audio), "wb") as clip:
            clip.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            clip.writeframes(b"\x00\x00\xaa\x0a" * 12000)
        result = json.loads(
            self.run_step(
                PUBLISH,
                self.draft,
                "--draft-id",
                draft_id,
                "--audio",
                audio,
                "--score",
                "综合=8.0",
                "1=8.4",
                "--cue",
                "0:02=收尾很轻",
                "--excerpt",
                "有些仓促",
            )
        )
        self.assertEqual(result["source_sha256"], sha256(original).hexdigest())
        self.assertEqual(result["path"], str(self.out.resolve()))
        self.assertEqual(result["warnings"], [])
        self.assertEqual((result["sections"], result["scores"], result["cues"]), (2, 1, 2))
        page = self.out.read_text(encoding="utf8")
        self.assertIn(result["source_sha256"], page)
        self.assertIn("旋律短，和声却一直延伸", page)
        self.assertNotIn("一段导语", page)
        self.assertIn("一段导语".encode(), self.source.read_bytes())
        self.assertIn('id="limits-title">不足与局限', page)
        self.assertIn('title="跳到总评"', page)
        self.assertIn("1.wav", page)
        self.assertEqual(self.draft.read_bytes(), original)

    def test_no_unchanged_copy_or_heading_only_changes(self):
        source_id = self.begin()
        self.end(source_id, path=self.source, ok=False)
        self.end(source_id, ok=False)
        text = self.source.read_text(encoding="utf-8-sig")
        for data in (
            "",
            "# 只有标题",
            text,
            text.replace("沐《薄雾》", "云《晴》"),
            text.replace("一段导语。", "**一段导语**！").replace("旋律与和声", "曲调"),
        ):
            self.draft.write_text(data, encoding="utf8")
            self.end(source_id, ok=False)
        self.assertFalse(self.out.exists())

    def test_both_checksums_are_bound_to_their_respective_stage(self):
        source_id = self.begin()
        self.draft.write_text("已经编辑过的内容。", encoding="utf8")
        self.end("0" * 16, ok=False)
        self.run_step("finish.py", self.source, "--final", self.draft, ok=False)
        self.run_step("finish.py", self.source, "--source-id", source_id, ok=False)
        self.run_step(PUBLISH, self.draft, "--draft-id", source_id, ok=False)
        self.source.write_text("被覆盖的初稿。", encoding="utf8")
        self.end(source_id, ok=False)
        self.assertFalse(self.out.exists())

    def test_suggests_an_unused_filename_without_touching_older_files(self):
        self.source.write_text("待编辑的文章。", encoding="utf8")
        self.draft.write_text("旧稿", encoding="utf8")
        other = self.draft.with_name("O'Brien 词与曲-2.html")
        other.write_bytes(b"previous")
        result = self.run_step("finish.py", self.source)
        self.assert_quoted_path(self.draft.with_name("O'Brien 词与曲-3.md"), result)
        self.assertEqual(self.draft.read_text(encoding="utf8"), "旧稿")
        self.assertEqual(other.read_bytes(), b"previous")

    def test_explicit_as_is_path_keeps_user_text(self):
        self.draft.write_text("作者要求保留的原文。", encoding="utf8")
        result = self.run_step("finish.py", self.draft, "--as-is")
        self.assertIn(sha256(self.draft.read_bytes()).hexdigest()[:16], result)
        self.assertIn(str(PUBLISH), result)
        self.assertNotIn("--final", result)
        self.assertEqual(list(self.root.iterdir()), [self.draft])

    def test_complete_reaction_goes_directly_to_the_original_layout(self):
        text = "# 沐《薄雾》\n\n## 为什么第一遍没发现？\n\n慢了半拍。\n\n## 改口\n\n我又听了一遍。"
        self.draft.write_text(text, encoding="utf8")
        for path, extra in ((self.draft, ()), (self.source, ("--as-is",))):
            path.write_text(text, encoding="utf8")
            handoff = self.run_step("finish.py", path, *extra)
            key = sha256(path.read_bytes()).hexdigest()[:16]
            self.assertIn(f"--draft-id {key} --original", handoff)
            self.assertNotIn("--source-id", handoff)
            self.assertNotIn("--final", handoff)
        result = json.loads(self.run_step(PUBLISH, self.draft, "--draft-id", key, "--original"))
        self.assertTrue(result["original"])
        self.assertEqual(result["scores"], 0)
        page = self.out.read_text(encoding="utf8")
        self.assertIn("为什么第一遍没发现？", page)
        self.assertIn("我又听了一遍。", page)
        self.assertEqual(page.count("<details open>"), 2)
        self.assertEqual(self.draft.read_text(encoding="utf8"), text)

    def test_optional_edit_preserves_the_two_stage_workflow(self):
        self.draft.write_text("另一篇原评。", encoding="utf8")
        result = self.run_step("finish.py", self.draft, "--edit")
        self.assertIn("--source-id", result)
        self.assertIn("--as-is", result)
        self.assertNotIn("--draft-id", result)
        self.assertIn((SCRIPTS / "after_submit/edit.md").read_text(encoding="utf8").strip(), result)
        self.assertFalse(self.out.exists())

    def test_song_requirements_stay_in_skill_and_out_of_editing_advice(self):
        skill = (SCRIPTS.parent / "SKILL.md").read_text(encoding="utf8")
        self.assertIn("--song", skill)
        self.assertIn("1800–3000", skill)
        positions = [skill.index(topic) for topic in SONG_TOPICS]
        self.assertEqual(sorted(positions), positions)
        self.draft.write_text("只想改一句。", encoding="utf8")
        for reply in (self.run_step("finish.py", "--text"),
                      self.run_step("finish.py", self.draft, "--edit")):
            self.assertNotIn("1800–3000", reply)
            for topic in SONG_TOPICS:
                self.assertNotIn(topic, reply)

    def test_new_song_length_boundaries_and_preservation(self):
        for size in (1799, 1800, 3000, 3001):
            with self.subTest(size=size):
                body = "# 歌名\n\n" + "".join(
                    f"## {i:02}｜{name}：小标题\n\n" + "声" * (size - 1600 if i == 1 else 200) + "。\n\n"
                    for i, name in enumerate(SONG_TOPICS, 1)
                )
                self.draft.write_text(body, encoding="utf8")
                expected = 1800 <= size <= 3000
                reply = self.run_step("finish.py", self.draft, "--song", ok=expected)
                self.assertIn("--original" if expected else "1800–3000", reply)
                self.assertEqual(self.draft.read_text(encoding="utf8"), body)
                self.assertFalse(self.out.exists())

    def test_new_song_checks_all_nine_bodies_without_restricting_existing_reviews(self):
        parts = [f"## {name}\n\n" + "听" * 230 + "。\n\n" for name in SONG_TOPICS]
        for variant, issue in (
            (parts[:-1] + ["## 结语\n\n尾声。"], "综合评价"),
            (parts[:-1] + ["## 综合评价\n\n"], "缺少正文"),
            (parts[::-1], "依次各写一节"),
            (parts + parts[:1], "依次各写一节"),
        ):
            with self.subTest(issue=issue):
                self.draft.write_text("".join(variant), encoding="utf8")
                self.assertIn(issue, self.run_step("finish.py", self.draft, "--song", ok=False))
                self.assertIn("--original", self.run_step("finish.py", self.draft, "--as-is"))
        self.draft.write_text("".join(parts) + "## 不足与局限\n\n几处重复。\n\n## 结语\n\n尾声。", encoding="utf8")
        self.assertIn("--original", self.run_step("finish.py", self.draft, "--song"))

    def test_legacy_verdict_passes_without_rewriting_the_original(self):
        old = (*SONG_TOPICS[:-1], "审美评价｜我会留哪几秒")
        text = "".join(f"## {name}\n\n" + "听" * 210 + "。\n\n" for name in old)
        self.draft.write_text(text, encoding="utf8")
        key = sha256(self.draft.read_bytes()).hexdigest()[:16]
        self.assertIn(key, self.run_step("finish.py", self.draft, "--song"))
        self.run_step(PUBLISH, self.draft, "--draft-id", key, "--original")
        self.assertIn(old[-1], self.out.read_text(encoding="utf8"))
        self.assertEqual(self.draft.read_text(encoding="utf8"), text)

    def test_text_only_never_writes_files_or_mentions_delivery_details(self):
        result = self.run_step("finish.py", "--text")
        self.assertIn((SCRIPTS / "after_submit/edit.md").read_text(encoding="utf8").strip(), result)
        self.assertNotRegex(result, r"(?i)HTML|卡片|评分|--final|--score|--cue|publish\.py|--draft-id")
        self.assertFalse(list(self.root.iterdir()))

    def test_revision_after_handoff_stops_publication(self):
        draft_id = self.submit()
        self.draft.write_bytes(self.draft.read_bytes() + b"!")
        self.run_step(PUBLISH, self.draft, "--draft-id", draft_id, ok=False)
        self.assertFalse(self.out.exists())

    def test_collision_never_overwrites_an_earlier_review(self):
        draft_id = self.submit()
        self.out.write_bytes(b"previous")
        self.run_step(PUBLISH, self.draft, "--draft-id", draft_id, ok=False)
        self.assertEqual(self.out.read_bytes(), b"previous")
        result = json.loads(
            self.run_step(
                PUBLISH,
                self.draft,
                "--draft-id",
                draft_id,
                "-o",
                "新版.html",
            )
        )
        self.assertEqual(result["audio"], "none")
        self.assertTrue((self.root / "新版.html").is_file())

    def test_default_markdown_name(self):
        name = self.root / "review.md"
        name.write_text("一篇已经写好的乐评。", encoding="utf-8")
        self.assertIn(str(name), self.run_step("finish.py"))


if __name__ == "__main__":
    unittest.main()
