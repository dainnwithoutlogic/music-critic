"""Behavior checks for turning ordinary Markdown into an offline review."""
from hashlib import sha256
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "after_submit"))
import publish as card


class CardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.draft = self.root / "原稿.md"
        self.html = self.root / "结果.html"

    def make(self, text, **kwargs):
        original = text.encode("utf-8-sig")
        self.draft.write_bytes(original)
        receipt = card.render(self.draft, self.html, **kwargs)
        result = self.html.read_text(encoding="utf-8")
        self.assertEqual(original, self.draft.read_bytes())
        self.assertEqual(sha256(original).hexdigest(), receipt["source_sha256"])
        self.assertIn(receipt["source_sha256"], result)
        for target in re.findall('aria-controls="([^"]+)"', result):
            self.assertIn(f'id="{target}"', result)
        return receipt, result

    def test_score_table_and_sections_do_not_need_an_annotation_file(self):
        receipt, html = self.make(
            "# 云《晴》乐评\n\n**导语**\n\n接着说。\n\n## 01｜旋律与和声：留白\n\n"
            "> 引用原句\n\n- 细听\n- 重音\n\n## 02｜混音与空间\n\n### 近处\n\n听见**呼吸**。\n\n"
            "## 03｜综合评价\n\n| 维度 | 评分 | 评语 |\n|---|---:|---|\n"
            "| 混音与层次 | 8.2 | 原话 |\n| 旋律与和声 | 9.1 | 评语 |\n| **综合评分** | **8.4 / 10** | 总评 |\n"
        )
        self.assertEqual((receipt["sections"], receipt["scores"], receipt["overall"]), (3, 2, 8.4))
        self.assertEqual(receipt["audio"], "none")
        self.assertIn('<h1 id="song">晴</h1>', html)
        self.assertIn('<p class="meta">云</p>', html)
        self.assertIn("<strong>导语</strong>", html)
        self.assertIn("接着说。", html)
        for node in (
            "<blockquote>",
            "<li>重音</li>",
            "<h3>近处</h3>",
            "<strong>呼吸</strong>",
            "<td>原话</td>",
        ):
            self.assertIn(node, html)
        sections = re.findall(r"<article.*?</article>", html, re.S)
        for value, sec in zip(["9.1", "8.2", "8.4"], sections, strict=True):
            self.assertIn(">" + value + "</b>", sec)
        self.assertIn('aria-controls="part-2" title="查看混音与层次的解析"', html)
        self.assertEqual(list(self.root.glob("*.json")), [])

    def test_no_heading_no_score_no_network(self):
        receipt, html = self.make("一句话，0:13 可以听见。\n\n还有第二段。")
        self.assertEqual(
            (receipt["sections"], receipt["scores"], receipt["overall"], receipt["cues"]),
            (1, 0, None, 0),
        )
        self.assertNotIn('<button class="grade"', html)
        self.assertNotIn('<button type="button" class="listen-word"', html)
        self.assertIn('<div class="player" hidden>', html)
        self.assertIn("还有第二段。", html)
        self.assertNotIn('id="frame-viewer"', html)
        self.assertNotIn("initMovie", html)

    def test_original_keeps_a_long_argument_and_score_table_in_place(self):
        paragraph = "听完最后一次副歌才知道开头那几秒是什么意思。" * 180
        draft = (
            "# 云《门》\n\n**这一刻我改了主意。**\n\n## 一、为什么是那次换气？\n\n"
            + paragraph + "\n\n### 我仍然有点怀疑\n\n> 留下这个疑问。\n\n"
            "## 不足与局限\n\n过渡急了。\n\n## 结语\n\n"
            "| 原来的判断 | 评分 |\n|---|---|\n| 声音的距离 | 9.4/10 |\n| 综合 | 8.7/10 |\n\n最后一句。"
        )
        receipt, page = self.make(draft, original=True)
        self.assertEqual((receipt["sections"], receipt["scores"], receipt["overall"]), (3, 1, 8.7))
        self.assertEqual(page.count(paragraph), 1)
        self.assertEqual(page.count("<details open>"), 3)
        self.assertIn("一、为什么是那次换气？", page)
        self.assertIn("<h3>我仍然有点怀疑</h3>", page)
        self.assertIn("<blockquote>", page)
        self.assertNotIn('class="ratings"', page)
        self.assertIn("<td>声音的距离</td>", page)
        self.assertLess(page.index("过渡急了。"), page.index("<td>声音的距离</td>"))
        self.assertLess(page.index("<td>声音的距离</td>"), page.index("最后一句。"))

    @patch.object(card, "waveform", return_value=(180, "M2 1v20"))
    def test_original_does_not_turn_a_reference_track_into_a_local_cue(self, _):
        receipt, page = self.make(
            "# 云《门》\n\n## [对听](https://example.org/interview)\n\n"
            "[原曲 01:39](https://example.org/score?a=1&t=99) 对照 **00:21–00:31**。\n\n"
            "再听一遍换气。\n\n| 时间 | 段落 |\n|---|---|\n| 1:08 | 第二遍 |",
            original=True, audio=self.root / "take.wav", cue=["00:10=换气"],
        )
        self.assertEqual(receipt["cues"], 3)
        self.assertIn('href="https://example.org/score?a=1&amp;t=99"', page)
        self.assertIn('rel="noopener noreferrer">原曲 01:39</a>', page)
        self.assertNotIn('data-start="99"', page)
        self.assertIn('data-start="21"', page)
        self.assertIn('data-start="68"', page)
        self.assertIn(">换气</button>", page)

    def test_original_never_autoloads_images_or_uses_a_file_link(self):
        _, page = self.make(
            "# 《门》\n\n## 来源\n\n[本地](file:///private) ![图](https://example.org/poster) "
            "[可疑](https://example.org@invalid.net) <script>bad()</script>",
            original=True,
        )
        self.assertIn("本地", page)
        self.assertIn("图", page)
        self.assertNotIn('href="file:', page)
        self.assertNotIn('href="https://example.org@', page)
        self.assertNotIn('<img', page)
        self.assertNotIn('<script>bad()', page)

    def test_original_mv_retains_the_frame_viewer_and_the_full_review(self):
        still = self.root / "镜头.jpg"
        still.write_bytes(b"image")
        receipt, page = self.make(
            "# 《门》\n\n## 车窗\n\n01:09 镜头没有动。\n\n## 结尾\n\n只剩树根。",
            original=True, mv="https://www.bilibili.com/video/BV1aj3C66EX8/", still=[f"01:09=窗外={still}"],
        )
        self.assertEqual((receipt["stills"], receipt["cues"], receipt["warnings"]), (1, 1, []))
        self.assertEqual(page.count("<details open>"), 2)
        self.assertIn('id="frame-viewer"', page)
        self.assertIn('href="https://www.bilibili.com/video/BV1aj3C66EX8/?t=69"', page)

    def test_mv_has_click_to_open_links_and_retains_the_original_part(self):
        receipt, page = self.make(
            "# 云《门》｜回到原处\n\n00:03 开场。\n\n## 车窗：机位没有变\n\n"
            "01:09.5–01:11 换了衣服。\n\n## 不足与局限\n\n镜头移早了。",
            mv="https://www.bilibili.com/zh-Hans/video/BV1aj3C66EX8/?p=2&spm_id_from=314&t=55",
            cue=["2:13=镜头移早了"], score=["1=9.3"],
        )
        self.assertEqual((receipt["sections"], receipt["cues"], receipt["scores"]), (1, 3, 1))
        self.assertEqual(receipt["mv"], "B 站")
        self.assertIn("MV 乐评", page)
        self.assertIn("机位没有变", page)
        self.assertNotIn("单曲乐评", page)
        self.assertNotIn("spm_id_from", page)
        self.assertNotIn("t=55", page)
        for second in (3, 69, 133):
            self.assertIn(f'href="https://www.bilibili.com/video/BV1aj3C66EX8/?p=2&amp;t={second}"', page)
        self.assertNotIn("<iframe", page)
        self.assertNotIn('src="https:', page)
        self.assertIn('data-start="69.5"', page)

    def test_mv_youtube_links_keep_only_the_video_id(self):
        for url in (
            "https://youtu.be/mV1Fg9Dlfl0?si=abc&t=32",
            "https://www.youtube.com/watch?v=mV1Fg9Dlfl0&list=private",
            "https://m.youtube.com/shorts/mV1Fg9Dlfl0",
        ):
            with self.subTest(url=url):
                movie = card.movie_source(url, self.html)
                self.assertEqual(movie.link(69.5), "https://www.youtube.com/watch?v=mV1Fg9Dlfl0&t=69s")

    def test_mv_inline_stills_preserve_text_and_have_no_script_injection(self):
        path = self.root / "车窗=1.jpg"
        path.write_bytes(b"test")
        receipt, page = self.make(
            "## 回到车内\n\n00:09 变了。", mv="",
            still=[f"00:09=窗外的黑衣={path}", f"01:09=<script>bad</script>={path}"],
        )
        self.assertEqual((receipt["mv"], receipt["stills"], receipt["cues"]), ("picker", 2, 1))
        self.assertEqual(len(receipt["warnings"]), 1)
        self.assertIn("01:09", receipt["warnings"][0])
        self.assertIn("data:image/jpeg;base64,dGVzdA==", page)
        self.assertNotIn(str(path), page)
        self.assertNotIn("<script>bad", page)
        self.assertIn('id="compare"', page)
        self.assertNotIn('href="https:', page)

    @patch.object(card, "waveform", return_value=(548.2, "M2 15v14"))
    def test_shareable_album_keeps_wave_but_never_the_local_path(self, waveform):
        receipt, page = self.make(
            "# 《Test》\n\n## 听歌\n\n01:07 和 08:28。\n\n[引用 03:00](https://example.org/)",
            original=True, audio=self.root / "private-original.wav",
            listen_url="https://www.bilibili.com/video/BV1Ektfe4Ewd/?p=2&from=test",
        )
        self.assertEqual((receipt["cues"], receipt["audio"]), (2, "B 站"))
        self.assertNotIn("private-original", page)
        self.assertNotIn("from=test", page)
        self.assertIn("M2 15v14", page)
        self.assertIn("BV1Ektfe4Ewd/?p=2&amp;t=508", page)
        self.assertIn("BV1Ektfe4Ewd/?p=2&amp;t=67", page)
        self.assertNotIn("t=180", page)

    def test_online_card_rejects_embedded_recording_before_writing(self):
        with self.assertRaisesRegex(ValueError, "--embed-audio"):
            self.make("测试", audio=self.root / "private.wav", embed_audio=True,
                      listen_url="https://youtu.be/VhEoCOWUtcU")
        self.assertFalse(self.html.exists())

    def test_shareable_audio_requires_verified_track_and_public_page(self):
        for options in (dict(listen_url="https://youtu.be/VhEoCOWUtcU"),
                        dict(listen_url="file:///private", audio=self.draft),
                        dict(listen_url="https://example.com/", audio=self.draft)):
            with self.assertRaises(ValueError):
                self.make("文字", **options)

    def test_local_movie_links_and_cues_need_no_audio(self):
        path = self.root / "sample #1.mp4"
        path.write_bytes(b"movie")
        receipt, page = self.make("镜头里有云。", mv=path, cue=["0:02.25=有云"])
        self.assertEqual((receipt["audio"], receipt["mv"], receipt["cues"]), ("none", "local", 1))
        self.assertIn('<video controls playsinline preload="none" src="sample%20%231.mp4"', page)
        self.assertIn('data-start="2.25"', page)
        self.assertNotIn("data:video", page)
        self.assertNotIn("https://", page)

    def test_mv_rejects_untrusted_urls_and_mistyped_options(self):
        for url in (
            "javascript:alert(1)", "file:///C:/secret.mp4", "https://youtube.com.evil/watch?v=mV1Fg9Dlfl0",
            "https://www.bilibili.com@invalid.test/video/BV1aj3C66EX8/",
            "https://www.bilibili.com/video/BV1aj3C66EX8/?p=x", "https://youtu.be/invalid",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.make("正文", mv=url)
        for options in (dict(still=["bad"]), dict(mv="", still=["bad"]), dict(mv="", audio=self.draft)):
            with self.subTest(options=options), self.assertRaises(ValueError):
                self.make("正文", **options)
        self.assertFalse(self.html.exists())

    def test_extra_scores_never_override_a_grade_in_the_draft(self):
        receipt, html = self.make(
            "# 写给雨天\n\n## 旋律与和声（9.1 / 10）\n\n内容\n\n## 演奏\n\n内容二\n\n## 总评\n\n综合评分 8.3/10",
            score=["1=7.0", "2=8.5", "综合=7.5"],
        )
        self.assertEqual(receipt["overall"], 8.3)
        self.assertEqual(receipt["scores"], 2)
        self.assertIn(">8.5</b>", html)
        self.assertNotIn(">7.0</b>", html)
        self.assertNotIn(">7.5</b>", html)

    def test_duration_and_timeline_are_not_ratings(self):
        receipt, _ = self.make("## 3分钟的变化\n\n| 时间 | 段落 | 次数 |\n|---|---|---|\n|0:11|鼓|2|")
        self.assertEqual(receipt["scores"], 0)
        self.assertIsNone(receipt["overall"])

    def test_offline_markup_escapes_untrusted_input(self):
        _, html = self.make(
            "# 《门》\n\n## 词\n\n<script>alert(0)</script>\n\n![图](https://example.org/image)\n",
            title='"</title><script>bad</script>',
            artist='<img onerror="oops">',
        )
        self.assertIn("&lt;script&gt;alert(0)&lt;/script&gt;", html)
        self.assertNotIn("<script>bad", html)
        self.assertNotIn("<img", html)
        self.assertNotIn('href="https:', html)
        self.assertEqual(html.count("<script>"), 1)

    @patch.object(card, "waveform", return_value=(60.0, "M2 1v20"))
    def test_clickable_prose_and_time_ranges_in_tables(self, _):
        receipt, html = self.make(
            "# 歌\n\n第一句 **00:03—00:08**。\n\n## 节奏\n\n"
            "一处弱拍。到 1:01 已经结束。\n\n|时间|段落|\n|---|---|\n|0:09|间奏|\n",
            audio=self.root / "a + #.wav",
            cue=["0:05=弱拍"],
        )
        self.assertEqual(receipt["cues"], 3)
        self.assertEqual(receipt["audio"], "linked")
        self.assertEqual(len(receipt["warnings"]), 1)
        self.assertIn('src="a%20%2B%20%23.wav"', html)
        self.assertNotIn("data:audio", html)
        self.assertIn(">00:03—00:08</button>", html)
        self.assertIn(">弱拍</button>", html)
        self.assertIn(">0:09</button></td>", html)
        self.assertIn("到 1:01 已经结束。", html)
        self.assertNotIn('data-start="61"', html)

    @patch.object(card, "waveform", return_value=(15.1, ""))
    def test_ambiguous_excerpts_are_not_invented(self, _):
        receipt, html = self.make(
            "## 编曲\n\n太密了。\n\n## 演唱\n\n太密了。\n\n咬字容易被遮住。",
            audio=self.root / "b.wav",
            cue=["0:10=太密"],
            excerpt=["太密", "咬字"],
        )
        self.assertEqual((receipt["cues"], len(receipt["warnings"])), (0, 2))
        self.assertEqual(html.count("咬字容易被遮住。"), 2)
        self.assertEqual(html.count("太密了。"), 2)
        self.assertIn('class="limits"', html)

    @patch.object(card, "waveform", return_value=(160.0, ""))
    def test_precise_cues_cannot_change_an_existing_timestamp(self, _):
        receipt, html = self.make(
            "## 编曲\n\n词尾在颤。直到 2:06 才回来。",
            audio=self.root / "c.wav",
            cue=["00:28.5=词尾在颤", "01:54.3=直到 2:06"],
        )
        self.assertEqual(receipt["cues"], 2)
        self.assertEqual(len(receipt["warnings"]), 1)
        self.assertIn('data-start="28.5"', html)
        self.assertIn('data-start="126"', html)
        self.assertNotIn('data-start="114.3"', html)

    def test_invalid_destination_does_not_corrupt_source(self):
        self.draft.write_text("保留", encoding="utf-8")
        with self.assertRaises(ValueError):
            card.render(self.draft, self.draft)
        self.assertEqual(self.draft.read_text(encoding="utf-8"), "保留")

    def test_numbered_bold_headings_and_sectionless_intro(self):
        receipt, html = self.make("**一、开头**\n\n第一段。\n\n**二、结尾**\n\n第二段。")
        self.assertEqual(receipt["sections"], 2)
        self.assertIn("第一段。", html)
        self.assertIn("第二段。", html)

    def test_verified_nine_sections_keep_text_and_original_ratings_with_free_titles(self):
        draft = "# 云《晴》\n\n开场。\n\n" + "".join(
            f"## 第{i}次尝试{'（9.2 / 10）' if i == 2 else ''}\n\n第{i}段正文。\n\n"
            for i in range(1, 10)
        )
        receipt, html = self.make(
            draft, nine=True, score=["综合=8.4"] + [f"{i}=8.1" for i in range(1, 9)]
        )
        self.assertEqual((receipt["sections"], receipt["scores"], receipt["overall"]), (9, 8, 8.4))
        self.assertIn('aria-controls="part-9" title="跳到总评"', html)
        self.assertIn('title="第1次尝试">风格与审美</span>', html)
        self.assertIn('title="第9次尝试">综合评价</span>', html)
        self.assertIn(">9.2</b>", html)
        self.assertEqual(html.count('class="section-score"'), 9)
        for i in range(1, 10):
            self.assertEqual(html.count(f"第{i}段正文。"), 1)
        self.assertIn('title="查看旋律与和声的解析"', html)

    def test_section_order_requires_explicit_confirmation(self):
        text = "".join(f"## 自定小标题{i}\n\n原文。\n\n" for i in range(9))
        _, html = self.make(text)
        self.assertNotIn("混音与空间", html)
        self.assertIn('class="heading">自定小标题8</span>', html)
        with self.assertRaisesRegex(ValueError, "章节数"):
            self.make("## 另一个结构\n\n保持原样。", nine=True)

    @patch.object(card, "waveform", return_value=(90, "M2 1v20"))
    def test_written_criticism_and_closing_are_separate_from_scores(self, _):
        draft = "# 云《晴》\n\n导语。\n\n" + "".join(
            f"## {label}\n\n原第{i}节。\n\n" for i, label in enumerate(card.DIMENSIONS, 1)
        )
        receipt, page = self.make(
            draft + "## 不足与局限\n\n### 第二段的节奏\n\n字头被遮住了。\n\n"
            "试着听鼓声。\n\n### 尾声的低音\n\n1:08 进得稍早。\n\n"
            "## 结语\n\n雨声渐弱。**窗开了。**",
            nine=True, score=["综合=8.5"] + [f"{i}=8.1" for i in range(1, 9)],
            audio=self.root / "试听.wav", cue=["0:26=字头"], excerpt=["原第9节"],
        )
        self.assertEqual((receipt["sections"], receipt["scores"], receipt["cues"]), (9, 8, 2))
        self.assertTrue(receipt["critique"] and receipt["closing"])
        self.assertFalse(receipt["warnings"])
        self.assertEqual(page.count('class="section-score"'), 9)
        self.assertIn('aria-controls="part-9" title="跳到总评"', page)
        chapters, tail = page.split('<aside class="limits"')
        issues, ending = tail.split('<section class="closing"')
        self.assertNotIn("第二段的节奏", chapters)
        self.assertIn('id="limits-title">不足与局限', issues)
        self.assertNotIn("原第9节", tail)
        self.assertEqual(issues.count("<li>"), 2)
        self.assertIn('data-start="26"', issues)
        self.assertIn('data-start="68"', issues)
        self.assertIn("试着听鼓声。", issues)
        self.assertEqual(page.count("字头"), 2)  # visible phrase and accessible label
        self.assertIn("雨声渐弱。<strong>窗开了。</strong>", ending)
        self.assertEqual(page.count("窗开了。"), 1)
        self.assertNotIn("<details>", tail)

    def test_closing_alone_never_promotes_a_verdict_to_criticism(self):
        receipt, page = self.make(
            "## 歌词\n\n第一段。\n\n## 审美评价\n\n总的判断。\n\n## 结语\n\n天亮了。",
            excerpt=["总的判断"], score=["综合=8.6"],
        )
        self.assertEqual((receipt["sections"], receipt["critique"], receipt["closing"]), (2, False, True))
        self.assertEqual(page.count("总的判断。"), 1)
        self.assertIn('aria-controls="part-2" title="跳到总评"', page)
        self.assertNotIn('<aside class="limits"', page)

    def test_legacy_excerpt_cannot_reprint_aesthetic_evaluation(self):
        receipt, page = self.make("## 旋律\n\n开头。\n\n## 审美评价\n\n整体判断。", excerpt=["整体判断"])
        self.assertFalse(receipt["critique"] or receipt["closing"])
        self.assertEqual(page.count("整体判断。"), 1)
        self.assertEqual(len(receipt["warnings"]), 1)

    def test_criticism_without_closing_keeps_body_and_no_empty_tail(self):
        receipt, page = self.make("## 人声\n\n轻。\n\n## 不足与取舍\n\n尾音被盖住了。")
        self.assertTrue(receipt["critique"])
        self.assertFalse(receipt["closing"])
        self.assertIn('id="limits-title">不足与取舍', page)
        self.assertEqual(page.count("尾音被盖住了。"), 1)
        self.assertNotIn('<section class="closing"', page)


if __name__ == "__main__":
    unittest.main()
