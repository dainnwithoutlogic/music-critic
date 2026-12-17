"""Render an existing Markdown review as an offline card. Never edit the draft."""
import argparse
from array import array
import base64
from dataclasses import dataclass, field
from hashlib import sha256
from html import escape
import json
import math
import os
from pathlib import Path
import random
import re
from string import Template
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, quote, urlsplit

from markdown_it import MarkdownIt

ASSETS = Path(__file__).resolve().parents[2] / "assets"
MD = (
    MarkdownIt("commonmark", {"html": False})
    .disable(["link", "image", "autolink", "reference"])
    .enable("table")
)
CLOCK = r"\d{1,3}[:：][0-5]\d(?:\.\d{1,3})?"
MOMENT = re.compile(rf"(?<![\d:：])({CLOCK})(?:\s*[-–—~～至到]\s*({CLOCK}))?(?!\d|[:：]\d)")
NUMBER = r"(?:10(?:\.0+)?|[0-9](?:\.\d+)?)"
MARK = re.compile(rf"(?<![\d.:：])({NUMBER})\s*(?:[/／]\s*10(?:\.0)?|分(?!钟|半|音符|贝|秒))(?![\d.])")
OVERALL = re.compile(r"^(?:全曲|总体|综合|整体|总分|总评|最终|审美评价|个人评分|评分|overall)", re.I)
ENUM = re.compile(r"^\s*(?:第?[一二三四五六七八九十\d]{1,3}\s*[、.．｜|）)·：:](?!\d)\s*|[①-⑳]\s*)")
TOPICS = ("风格", "旋律", "编曲", "节奏", "人声", "演绎", "歌词", "混音", "结构", "辨识度")
CRITIQUE_TITLE = "不足与局限"
DIMENSIONS = (
    "风格与审美",
    "旋律与和声",
    "编曲与音色",
    "节奏与律动",
    "人声与演绎",
    "歌词与叙事",
    "混音与空间",
    "结构与情绪",
    "综合评价",
)


@dataclass
class Part:
    label: str
    tokens: list
    scores: dict = field(default_factory=dict)
    original_label: str = ""
    header: object = None


def original_tokens(md, text):
    """Allow citations in the essay, with no automatic loads or playback inside links."""
    tokens = md.parse(text)
    for token in tokens:
        in_link = False
        allowed = False
        for child in token.children or ():
            if child.type == "link_open":
                in_link = True
                try:
                    url = urlsplit(child.attrGet("href") or "")
                    allowed = url.scheme == "https" and bool(url.hostname) and url.username is None
                except ValueError:
                    allowed = False
                if allowed:
                    child.attrSet("target", "_blank")
                    child.attrSet("rel", "noopener noreferrer")
                else:
                    child.tag, child.attrs = "span", {}
            elif child.type == "link_close":
                if not allowed:
                    child.tag = "span"
                in_link = False
            elif child.type == "image":
                # Keep the supplied caption. Only explicit local artwork is embedded.
                child.type = "text"
                child.meta["reference"] = True
            elif in_link:
                child.meta["reference"] = True
    return tokens


def plain(token):
    return "".join(
        c.content if c.type in ("text", "code_inline") else " " if c.type.endswith("break") else ""
        for c in token.children or []
    )


def clean(text):
    return ENUM.sub("", text).strip()


def get_parts(tokens, fallback):
    """Split only at top-level headings, leaving tables, lists and quotations intact."""
    title = ""
    if tokens[0].type == "heading_open" and tokens[0].tag == "h1":
        title, tokens = plain(tokens[1]), tokens[3:]
    headers = [i for i, t in enumerate(tokens) if t.type == "heading_open" and not t.level]
    if headers:
        level = min(tokens[i].tag for i in headers)
        headers = [i for i in headers if tokens[i].tag == level]
    else:
        # A standalone, numbered bold title is also common in conversational drafts.
        headers = [
            i
            for i, t in enumerate(tokens[:-2])
            if t.type == "paragraph_open"
            and not t.level
            and re.fullmatch(r"\*\*[^\n]{1,64}\*\*", tokens[i + 1].content)
            and ENUM.match(plain(tokens[i + 1]))
        ]

    def strip_rules(seq):
        while seq and seq[-1].type == "hr":
            seq = seq[:-1]
        return seq

    intro = strip_rules(tokens[: headers[0]]) if headers else []
    parts = [
        Part(clean(plain(tokens[i + 1])) or "乐评", strip_rules(tokens[i + 3 : j]), header=tokens[i + 1])
        for i, j in zip(headers, headers[1:] + [len(tokens)])
    ]
    return title or fallback, intro, parts or [Part("全文", tokens)]


def identity(heading, name, artist):
    match = re.search(r"《(.+?)》", heading)
    if match:
        prefix = re.sub(r"^(?:单曲)?乐评\s*[｜|:：·\-]*\s*", "", heading[: match.start()]).strip(
            " ·｜|-—"
        )
        if not artist and len(prefix) < 70:
            artist = prefix
        name = name or match[1]
        tail = re.sub(r"^(?:单曲)?乐评", "", heading[match.end() :].strip(" ·｜|-—：:")).strip(
            " ·｜|-—：:"
        )
        if tail == artist:
            tail = ""
        if prefix and prefix != artist:
            tail = heading
    else:
        name = name or heading
        tail = heading if name != heading else ""
    return name, artist or "", tail


def score_tables(tokens):
    """Only lift grades from explicitly scored table columns; keep the original table."""
    column = row = None
    for t in tokens:
        if t.type == "table_open":
            column = None
        elif t.type == "table_close":
            column = row = None
        elif t.type == "tr_open":
            row = []
        elif t.type == "inline" and row is not None:
            row.append(plain(t).strip())
        elif t.type == "tr_close" and row:
            if column is None:
                column = next(
                    (
                        i
                        for i, x in enumerate(row)
                        if i and re.search(r"分数|评分|得分|打分|分值|满分|score|rating", x, re.I)
                    ),
                    None,
                )
                continue
            if column >= len(row):
                continue
            match = re.fullmatch(rf"({NUMBER})(?:\s*(?:[/／]\s*10(?:\.0)?|分))?", row[column])
            if match and row[0]:
                yield clean(row[0]), float(match[1])


def section_name(label):
    return re.split(r"[:：｜|（(【\[]|\s+[-—]|(?<!\d)\d(?:\.\d+)?\s*/", label, 1)[0].strip(" ·—")


def assign_scores(parts, intro, heading, extras):
    marks = {}
    total = None
    final = next(
        (
            i
            for i, p in reversed(list(enumerate(parts, 1)))
            if OVERALL.match(p.label) or p.label.startswith(("结语", "结尾", "最后的话"))
        ),
        None,
    )

    def add(key, value, target):
        nonlocal total, final
        if OVERALL.match(key):
            if total is None:
                total = value
                final = final or target
            return
        if key in marks:
            return
        matches = [i for i, p in enumerate(parts, 1) if section_name(p.label) == key]
        if not matches:
            matches = [
                i
                for i, p in enumerate(parts, 1)
                if any(w in key and w in section_name(p.label) for w in TOPICS)
            ]
        if len(matches) == 1:
            target = matches[0]
        marks[key] = (value, target)
        if target and target != final and (matches or key == section_name(parts[target - 1].label)):
            parts[target - 1].scores[key] = value

    for key, value in score_tables(intro):
        add(key, value, None)
    for i, part in enumerate(parts, 1):
        for key, value in score_tables(part.tokens):
            add(key, value, i)
    for i, part in enumerate(parts, 1):
        if (m := MARK.search(part.original_label or part.label)) and not part.scores:
            add(section_name(part.label) or part.label, float(m[1]), i)
    if total is None:
        for line in [heading] + [plain(t) for t in intro + parts[-1].tokens if t.type == "inline"]:
            if (line == heading or re.match(r"^(?:我的)?(?:综合|总体|整体|总分|总评|评分)", line)) and (
                m := MARK.search(line)
            ):
                total = float(m[1])
                break
    for entry in extras:
        label, sep, value = entry.rpartition("=")
        if not sep or not label or not re.fullmatch(NUMBER, value):
            raise ValueError("附加评分请写 章节序号=分数 或 综合=分数")
        if label.isdecimal() and 1 <= int(label) <= len(parts):
            i = int(label)
            if not parts[i - 1].scores:
                add(section_name(parts[i - 1].label) or label, float(value), i)
        elif OVERALL.match(label):
            add(label, float(value), final)
        else:
            raise ValueError(f"没有对应章节：{label}")
    if total is not None and final:
        parts[final - 1].scores["综合"] = total
    return total, final, marks


def waveform(path, bars=225):
    # Decode only a low-rate mono envelope for the timeline.
    if not path.is_file():
        raise ValueError("音频文件不存在")
    pcm = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-nostdin",
            "-protocol_whitelist",
            "file,pipe",
            "-i",
            str(path),
            "-map",
            "0:a:0",
            "-ar",
            "4000",
            "-ac",
            "1",
            "-f",
            "s16le",
            "pipe:1",
        ],
        capture_output=True,
        check=True,
        timeout=90,
    ).stdout
    samples = array("h", pcm)
    if sys.byteorder == "big":
        samples.byteswap()
    if not samples:
        raise ValueError("音频没有可用采样")
    energy = []
    for i in range(bars):
        section = samples[i * len(samples) // bars : (i + 1) * len(samples) // bars]
        energy.append(math.sqrt(sum(x * x for x in section) / max(1, len(section))))
    peak = max(energy) or 1
    heights = [max(1, round(21 * (x / peak) ** 1.25)) for x in energy]
    return len(samples) / 4000, "".join(f"M{i*4+2} {22-h}v{h*2}" for i, h in enumerate(heights))


def embedded_track(path, expected=None):
    """Use a seekable MP3 with its own duration header. Never include tags or artwork."""
    if expected is not None and (not math.isfinite(expected) or expected <= 0):
        raise ValueError("请提供有效的完整曲长。")
    if not path.is_file():
        raise ValueError("音频文件不存在")
    with TemporaryDirectory() as folder:
        encoded = Path(folder) / "track.mp3"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file,pipe",
            "-i", str(path.resolve()), "-map", "0:a:0", "-map_metadata", "-1", "-map_chapters", "-1",
            "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "224k",
            "-write_xing", "1", str(encoded),
        ], capture_output=True, check=True, timeout=180)
        duration, wave = waveform(encoded)
        if expected is not None and abs(duration - expected) > min(1, expected * .01):
            raise ValueError("内嵌音频时长与整曲不符，请核对是否为试听或缺段。")
        data = base64.b64encode(encoded.read_bytes()).decode("ascii")
        return duration, wave, "data:audio/mpeg;base64," + data


def picture(path):
    types = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp"}
    kind = types.get(path.suffix.lower())
    if not kind or path.stat().st_size > 5_000_000:
        raise ValueError("封面或镜头请用 5 MB 以内的 JPG、PNG 或 WebP")
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f'<img alt="" src="data:image/{kind};base64,{data}">'


def jacket(title, cover, style="signal"):
    if cover:
        return picture(cover)

    if style == "signal":
        rings = "".join(
            f'<ellipse cx="240" cy="232" rx="192" ry="64" ' f'transform="rotate({i*2-65} 240 232)"/>'
            for i in range(49)
        )
        return Template((ASSETS / "signal.svg").read_text(encoding="utf8")).substitute(rings=rings)

    # A reproducible, original print for this title, independent of album artwork.
    rng = random.Random(title)
    hills = []
    for band, color in enumerate(("#b6b7a9", "#96a7a0", "#668589", "#38616a", "#163d4c")):
        points = []
        rough = 0
        for x in range(401):
            rough = rough * 0.86 + rng.uniform(-2.7, 2.7)
            y = 183 + 25 * band + 23 * math.sin(x / 57 + band * 2) + 8 * math.cos(x / 24 + band)
            y += 16 * math.cos(x / 91 + band / 2) + rough
            points.append(f"{x},{round(y)}")
        hills.append(f'<polygon fill="{color}" points="0,325 {" ".join(points)} 400,325"/>')
    ripples = []
    for _ in range(240):
        x, y = rng.randrange(400), rng.randrange(306, 400)
        ripples.append(f"M{x},{y}h{rng.randrange(2, 29)}")
    lettering = title if re.fullmatch(r"[\u3400-\u9fff]{1,5}", title) else ""
    return Template((ASSETS / "sleeve.svg").read_text(encoding="utf8")).substitute(
        hills="".join(hills), ripples="".join(ripples), lettering=lettering
    )


def clock_seconds(value):
    minute, second = re.split("[:：]", value)
    return int(minute) * 60 + float(second)


def media_path(path, output):
    path = path.resolve()
    try:
        return quote(Path(os.path.relpath(path, output.resolve().parent)).as_posix(), safe="/")
    except ValueError:  # Different Windows volumes
        return path.as_uri()


@dataclass(frozen=True)
class Movie:
    platform: str = ""
    url: str = ""
    local: str = ""

    def link(self, start=None):
        if not self.url or start is None:
            return self.url
        sep = "&" if "?" in self.url else "?"
        unit = "s" if self.platform == "YouTube" else ""
        return f"{self.url}{sep}t={int(start)}{unit}"

    def control(self, attrs, content, start=None):
        if self.url:
            href = escape(self.link(start))
            return f'<a {attrs} href="{href}" target="_blank" rel="noopener noreferrer">{content}</a>'
        return f'<button type="button" {attrs}>{content}</button>'


def movie_source(value, output):
    """Keep only the public video ID and part number. Never embed a remote player."""
    if not value:
        return Movie()
    value = str(value)
    if "://" not in value:
        path = Path(value)
        if not path.is_file():
            raise ValueError("本地 MV 文件不存在")
        return Movie(local=media_path(path, output))
    url = urlsplit(value)
    host = url.netloc.lower() if url.scheme == "https" else ""
    query = parse_qs(url.query)
    if host in {"www.bilibili.com", "bilibili.com", "m.bilibili.com"}:
        match = re.fullmatch(r"/(?:zh-Han[st]/)?video/(BV[0-9A-Za-z]{10}|av[0-9]+)/?", url.path)
        part = query.get("p", ["1"])[0]
        if match and re.fullmatch(r"[1-9][0-9]*", part):
            suffix = "" if part == "1" else "?p=" + part
            return Movie("B 站", f"https://www.bilibili.com/video/{match[1]}/{suffix}")
    if host in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}:
        video = ""
        if host == "youtu.be":
            video = url.path.strip("/")
        elif url.path == "/watch":
            video = query.get("v", [""])[0]
        elif url.path.startswith(("/shorts/", "/embed/")):
            video = url.path.split("/", 2)[2].rstrip("/")
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
            return Movie("YouTube", f"https://www.youtube.com/watch?v={video}")
    raise ValueError("请用 B 站或 YouTube 的 HTTPS 视频页、本地视频文件，或单用 --mv。")


def filmstrip(stills, movie, starts, warnings):
    shots = []
    for item in stills:
        clock, _, rest = item.partition("=")
        label, _, path = rest.partition("=")
        if not re.fullmatch(CLOCK, clock) or not label.strip() or not path:
            raise ValueError("镜头请写 分:秒=标题=图片路径")
        start = clock_seconds(clock)
        if start not in starts:
            warnings.append("正文无相同起点，只展示镜头与回看入口：" + clock)
        shots.append(
            f'<button type="button" class="still" aria-haspopup="dialog" data-start="{start:g}" '
            f'data-href="{escape(movie.link(start))}">{picture(Path(path))}'
            f'<span><time>{clock}</time><b>{escape(label)}</b></span></button>'
        )
    return Template((ASSETS / "mv.tpl").read_text(encoding="utf8")).substitute(
        strip="".join(shots),
        hide_strip="" if shots else "hidden",
        strip_hint="点图读解说，可选两帧对照" if len(shots) > 1 else "点击放大镜头",
        local=f'src="{movie.local}"' if movie.local else "",
    )


def playback(md, duration, tokens, cues, warnings, movie=None, online=None):
    """Turn explicit timecodes and optional unique phrases into accessible controls."""
    if not duration and movie is None:
        return []
    action = "回看" if movie else "回听"
    phrases = {}
    text = [
        c.content for t in tokens if t.type == "inline" for c in t.children
        if c.type == "text" and not c.meta.get("reference")
    ]
    for cue in cues:
        clock, _, phrase = cue.partition("=")
        if not re.fullmatch(CLOCK, clock):
            warnings.append(action + "时间须为 分:秒，可带毫秒：" + clock)
            continue
        if MOMENT.search(phrase):
            warnings.append("原文已有时间，按原稿定位：" + phrase)
            continue
        if not phrase or sum(s.count(phrase) for s in text) != 1:
            warnings.append(f"略过无法唯一匹配的{action}文字：" + cue)
            continue
        phrases[phrase] = clock
    pattern = re.compile(
        "|".join([*(re.escape(k) for k in sorted(phrases, key=len, reverse=True)), MOMENT.pattern])
    )
    starts = []

    def wrap(m):
        phrase = m[0]
        clock = phrases.get(phrase) or m[1]
        start = clock_seconds(clock)
        if duration and start >= duration:
            warnings.append("超出时长，保留原文：" + clock)
            return escape(phrase)
        starts.append(start)
        phrase = escape(phrase)
        if movie or online:
            target = movie or online
            label = f"在 {target.platform} {action}" if target.url else "回看 MV"
            return target.control(
                f'class="listen-word" data-start="{start:g}" data-clock="{clock}" '
                f'title="{label} {clock}" aria-label="{phrase}，{label} {clock}"',
                phrase, start,
            )
        return (
            f'<button type="button" class="listen-word" data-start="{start:g}" '
            f'data-clock="{clock}" title="从 {clock} 播放" '
            f'aria-label="{phrase}，从 {clock} 播放">{phrase}</button>'
        )

    def decorate(seq, idx, options, env):
        s = seq[idx].content
        if seq[idx].meta.get("reference"):
            return escape(s)
        out, pos = [], 0
        for m in pattern.finditer(s):
            out.extend((escape(s[pos : m.start()]), wrap(m)))
            pos = m.end()
        return "".join(out) + escape(s[pos:])

    md.renderer.rules["text"] = decorate
    return starts


def scorecard(total, final, marks):
    ring = board = ""
    if total is not None:
        tag = "button" if final else "div"
        action = f'aria-controls="part-{final}" title="跳到总评"' if final else 'role="img"'
        ring = f"""<{tag} class="overall" {action} aria-label="综合评分 {total:.1f} 分，满分 10 分">
          <svg viewBox="0 0 108 108" aria-hidden="true">
            <circle cx="54" cy="54" r="50" stroke="#e3e2d9"/>
            <circle cx="54" cy="54" r="50" stroke="var(--orange)" pathLength="100"
                    stroke-dasharray="{round(total*10)} 100" transform="rotate(-90 54 54)"/>
          </svg><b>{total:.1f}</b><span>综合评分</span></{tag}>"""
    if marks:
        links = []
        for label, (value, target) in marks.items():
            tag = "button" if target else "div"
            action = f'aria-controls="part-{target}" title="查看{escape(label)}的解析"' if target else ""
            links.append(
                f"""<{tag} class="grade" {action} style="--pct:{round(value*10)}%">
                <span>{escape(label)}</span><b>{value:.1f}</b><i aria-hidden="true"></i></{tag}>"""
            )
        hint = (
            '<span class="hint">点击分项查看解析 ↘</span>' if any(t for _, t in marks.values()) else ""
        )
        board = f"""<section class="ratings" aria-labelledby="marks">
          <div class="topics"><h2 id="marks">分项评分<small>SCORECARD</small></h2>{hint}</div>
          <div class="grades">{"".join(links)}</div>
          <p class="scale">满分 10 分</p>
        </section>"""
    return ring, board


def chapter(i, part, body):
    name, sep, subtitle = part.label.partition("：")
    caption = escape(name)
    if sep:
        caption += f"<small>{escape(subtitle)}</small>"
    original = ""
    if part.original_label and part.original_label != part.label:
        original = f' title="{escape(part.original_label)}"'
    grade = ""
    if part.scores and not MARK.search(part.label):
        marks = []
        for label, score in part.scores.items():
            label = f"<small>{escape(label)}</small>" if len(part.scores) > 1 else ""
            high = ' class="high"' if score >= 9 else ""
            marks.append(f"<span>{label}<b{high}>{score:.1f}</b><small>/ 10</small></span>")
        grade = f'<span class="section-score">{"".join(marks)}</span>'
    return f"""<article id="part-{i}" class="dimension">
      <details>
        <summary><span class="ordinal">{i:02}</span><span class="heading"{original}>{caption}</span>
          {grade}<span class="plus" aria-hidden="true"></span>
        </summary>
        <div class="body">{body}</div>
      </details>
    </article>"""


def full_review(parts, prose):
    """Keep the author's own headings, inline formatting, scores and ending in reading order."""
    links, chapters = [], []
    for i, part in enumerate(parts, 1):
        label = escape(part.label)
        caption = prose([part.header]) if part.header else label
        links.append(f'<a href="#part-{i}"><i>{i:02d}</i><span>{label}</span></a>')
        chapters.append(f"""<article id="part-{i}" class="dimension">
          <details open>
            <summary><span class="heading">{caption}</span><span class="plus" aria-hidden="true"></span></summary>
            <div class="body">{prose(part.tokens)}</div>
          </details>
        </article>""")
    index = ""
    if len(parts) > 1:
        index = (
            '<nav class="reading-index" aria-label="乐评目录"><strong>目录 <small>INDEX</small></strong>'
            + "".join(links) + "</nav>"
        )
    return index, "".join(chapters)


def take_tail(parts, labels, keep):
    """Separate only explicitly titled end matter. Leave the scored chapters in order."""
    if len(parts) > keep and parts[-1].label in labels:
        return parts.pop()
    return None


def critique(part, prose):
    """Group each written criticism with its own subheading, paragraphs and listening cues."""
    starts = [0] + [
        i for i, t in enumerate(part.tokens)
        if i and t.type == "heading_open" and t.tag == "h3" and not t.level
    ]
    blocks = "".join(
        f"<li>{prose(part.tokens[i:j])}</li>"
        for i, j in zip(starts, starts[1:] + [len(part.tokens)])
    )
    return f"""<aside class="limits" aria-labelledby="limits-title">
      <div class="topics"><h2 id="limits-title">{escape(part.label)}<small>CRITIQUE</small></h2></div>
      <ol>{blocks}</ol></aside>"""


def closing_note(part, prose):
    return f"""<section class="closing" aria-labelledby="closing-title">
      <h2 id="closing-title">{escape(part.label)}<small>CODA</small></h2>
      <div class="closing-text">{prose(part.tokens)}</div></section>"""


def legacy_excerpts(parts, excerpts, warnings, final):
    """Older cards used --excerpt to link back to individual musical observations."""
    blocks = []
    paragraphs = [
        (i, plain(t))
        for i, p in enumerate(parts, 1)
        if i != final and not OVERALL.match(p.label)
        for j, t in enumerate(p.tokens)
        if t.type == "inline" and j and p.tokens[j - 1].type == "paragraph_open"
    ]
    seen = set()
    for phrase in excerpts:
        hits = [(i, s) for i, s in paragraphs if phrase and phrase in s]
        if len(hits) != 1:
            warnings.append("略过无法唯一匹配的摘录：" + phrase)
            continue
        i, s = hits[0]
        if s in seen:
            continue
        seen.add(s)
        name = escape(section_name(parts[i - 1].label))
        blocks.append(
            f'<li><h3><button aria-controls="part-{i}">{name} ↗</button></h3><p>{escape(s)}</p></li>'
        )
    if not blocks:
        return ""
    return f"""<aside class="limits" data-excerpts aria-labelledby="limits-title">
      <div class="topics"><h2 id="limits-title">{CRITIQUE_TITLE}<small>CRITIQUE</small></h2></div>
      <ol>{"".join(blocks)}</ol></aside>"""


def render(
    review,
    output,
    *,
    audio=None,
    listen_url=None,
    embed_audio=False,
    expect_seconds=None,
    mv=None,
    still=(),
    title=None,
    artist=None,
    cover=None,
    art="signal",
    score=(),
    cue=(),
    excerpt=(),
    draft_id=None,
    nine=False,
    original=False,
):
    if embed_audio and listen_url is not None:
        raise ValueError("--embed-audio 和 --listen-url 分别用于离线内嵌和公开分享，请选一个。")
    if embed_audio and not audio:
        raise ValueError("--embed-audio 需要搭配 --audio 本地音频。")
    if expect_seconds is not None and not embed_audio:
        raise ValueError("--expect-seconds 请配合 --embed-audio 使用。")
    if mv is not None and audio:
        raise ValueError("可分别生成单曲和 MV 卡片，--audio 和 --mv 请选一个。")
    if listen_url is not None and (not audio or not str(listen_url).startswith("https://")):
        raise ValueError("--listen-url 需要同版 --audio 和已核对的 B 站或 YouTube HTTPS 链接。")
    if still and mv is None:
        raise ValueError("镜头图片请配合 --mv 使用。")
    if (
        review.suffix.lower() != ".md"
        or output.suffix.lower() != ".html"
        or (output.resolve() in {p.resolve() for p in (review, audio, cover) if p})
    ):
        raise ValueError("输入为 Markdown 原稿，输出须为另一个 .html 文件")
    raw = review.read_bytes()
    digest = sha256(raw).hexdigest()
    if draft_id is not None and draft_id != digest[:16]:
        raise ValueError("原稿与交稿时不符，未输出。请核对原稿和交稿编号。")
    text = raw.decode("utf-8-sig")
    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    tokens = original_tokens(md, text) if original else MD.parse(text)
    if not tokens:
        raise ValueError("原稿为空")
    heading, intro, parts = get_parts(tokens, title or review.stem)
    name, artist, subtitle = identity(heading, title, artist)
    keep = len(parts) if original else (len(DIMENSIONS) if nine else 1)
    closing = take_tail(parts, {"结语", "总结"}, keep)
    limits = take_tail(parts, {CRITIQUE_TITLE, "不足与取舍", "不足之处", "不足"}, keep)
    # Use conventional navigation labels only when the caller verified the order.
    if nine:
        if len(parts) != len(DIMENSIONS):
            raise ValueError("章节数与九维度不符，请去掉 --nine，保留原稿结构。")
        for part, label in zip(parts, DIMENSIONS, strict=True):
            part.original_label, part.label = part.label, label
    total, final, marks = assign_scores(parts, intro, heading, score)
    # The original table is already in the article. Do not duplicate it as a new rubric.
    ring, board = scorecard(total, final, {} if original and not score else marks)
    duration, wave, source = 0, "", ""
    online = movie_source(listen_url, output) if listen_url else None
    warnings = []
    if embed_audio:
        duration, wave, source = embedded_track(audio, expect_seconds)
    elif audio:
        duration, wave = waveform(audio.resolve())
        if not online:
            source = media_path(audio, output)
    movie = movie_source(mv, output) if mv is not None else None
    starts = playback(md, duration, tokens, cue, warnings, movie, online)

    def prose(seq):
        return md.renderer.render(seq, md.options, {})

    headline = escape(subtitle)
    if (
        not headline
        and len(intro) >= 3
        and intro[0].type == "paragraph_open"
        and re.fullmatch(r"\*\*[^\n]{1,105}\*\*", intro[1].content)
    ):
        headline = md.renderer.renderInline(intro[1].children, md.options, {})
        intro = intro[3:]
    intro_html = prose(intro)
    reading_start = reading_end = ""
    if original:
        index, contents = full_review(parts, prose)
        reading_start = f'<div class="reading">{index}'
        reading_end = "</div>"
        # Long prefaces and tables get the full article width instead of a narrow cover column.
        if len(intro_html) > 380 or any(t.type == "table_open" for t in intro):
            contents = f'<div class="body preface">{intro_html}</div>' + contents
            intro_html = ""
    else:
        contents = "".join(chapter(i, p, prose(p.tokens)) for i, p in enumerate(parts, 1))
    if limits:
        limits_html = critique(limits, prose)
    elif excerpt and not closing and not original:
        limits_html = legacy_excerpts(parts, excerpt, warnings, final)
    else:
        limits_html = ""
    closing_html = closing_note(closing, prose) if closing else ""
    movie_html = filmstrip(still, movie, starts, warnings) if movie else ""
    sleeve = jacket(name, cover or (Path(still[0].split("=", 2)[2]) if still else None), art)
    if movie:
        watch = f"在 {movie.platform} 观看原片 ↗" if movie.url else (
            "播放本地 MV" if movie.local else "选择本地 MV"
        )
        artwork = movie.control(
            'class="poster"',
            f'<span class="screen">{sleeve}</span><span class="watch-label">'
            f'<svg class="icon" aria-hidden="true"><use href="#play"/></svg><b>{watch}</b></span>',
        )
        if movie.url:
            artwork = (
                f'<div class="poster-wrap">{artwork}'
                '<button id="use-local" title="选择本机同版视频，在卡片内按时间播放">用本地 MV</button></div>'
            )
    else:
        artwork = (
            '<div class="art" aria-hidden="true"><div class="record"></div>'
            f'<div class="jacket">{sleeve}</div></div>'
        )
    html = Template((ASSETS / "layout.tpl").read_text(encoding="utf8")).substitute(
        title=escape(name),
        meta=escape(artist),
        headline=headline,
        intro=intro_html,
        artwork=artwork,
        kind="MV 乐评" if movie else ("歌曲 REACTION" if original else "单曲乐评"),
        reading_start=reading_start,
        reading_end=reading_end,
        reading_title="乐评全文" if original else "分项解析",
        reading_css=(ASSETS / "reading.css").read_text(encoding="utf8") if original else "",
        reading_js=(ASSETS / "reading.js").read_text(encoding="utf8") if original else "",
        notes="MV NOTES" if movie else "TRACK NOTES",
        hint="点击时间回看原片" if movie else "点击带 ▶ 的文字回听",
        movie=movie_html,
        mv_css=(ASSETS / "mv.css").read_text(encoding="utf8") if movie else "",
        mv_js=(ASSETS / "mv.js").read_text(encoding="utf8") if movie else "",
        overall=ring,
        scores=board,
        digest=digest,
        sections=contents,
        limits=limits_html,
        closing=closing_html,
        wave=wave,
        online=escape(online.url) if online else "",
        platform=online.platform if online else "",
        duration=duration,
        media_policy="data: blob:" if embed_audio else "'self' file: blob:",
        src=f'src="{source}"' if source else "",
        hidden="" if audio else "hidden",
        length=f"{int(duration)//60:02}:{int(duration)%60:02}",
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    opener = (lambda name, flags: os.open(name, flags, 0o600)) if embed_audio else None
    with open(output, "x", encoding="utf-8", opener=opener) as destination:
        destination.write(html)
    return dict(
        path=str(output.resolve()),
        original=original,
        sections=len(parts),
        critique=bool(limits_html),
        closing=bool(closing_html),
        overall=total,
        scores=len(marks),
        cues=len(starts),
        source_sha256=digest,
        audio=(online.platform if online else "embedded" if embed_audio else
               "linked" if source else "none"),
        **({"audio_seconds": duration} if embed_audio else {}),
        **({"mv": movie.platform or ("local" if movie.local else "picker"), "stills": len(still)}
           if movie else {}),
        warnings=warnings,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path)
    parser.add_argument("--draft-id", required=True, help="finish.py 返回的交稿编号")
    layout = parser.add_mutually_exclusive_group()
    layout.add_argument("--nine", action="store_true", help="已确认原稿按九个维度依次分节，用维度名导航")
    layout.add_argument("--original", action="store_true", help="连续展开原评，保留章节、原有表格和出处")
    parser.add_argument("-o", "--out", type=Path)
    media = parser.add_mutually_exclusive_group()
    media.add_argument("--audio", type=Path)
    playback_mode = parser.add_mutually_exclusive_group()
    playback_mode.add_argument("--listen-url", help="公开分享时只保留波形和同版 B 站或 YouTube 回听链接")
    playback_mode.add_argument("--embed-audio", action="store_true", help="将本地音频压缩并内嵌，生成可离线播放的单文件 HTML")
    parser.add_argument("--expect-seconds", type=float, help="内嵌时核验同版全曲秒数")
    media.add_argument("--mv", nargs="?", const="", help="MV 卡片，可附本地视频路径或 B 站、YouTube 网址")
    parser.add_argument("--still", nargs="+", default=[], help="分:秒=镜头标题=图片路径")
    parser.add_argument("--title")
    parser.add_argument("--artist")
    parser.add_argument("--cover", type=Path)
    parser.add_argument("--art", choices=["signal", "landscape"], default="signal")
    parser.add_argument(
        "--score", nargs="+", default=[], help="原稿无评分时补充 章节序号=分数 或 综合=分数"
    )
    parser.add_argument("--cue", nargs="+", default=[], help="分:秒=原文短语")
    parser.add_argument("--excerpt", nargs="+", default=[], help="兼容旧稿，仅从分项原文摘录")
    args = parser.parse_args()
    try:
        output = args.out or args.review.with_suffix(".html")
        receipt = render(
            args.review,
            output,
            audio=args.audio,
            listen_url=args.listen_url,
            embed_audio=args.embed_audio,
            expect_seconds=args.expect_seconds,
            mv=args.mv,
            still=args.still,
            title=args.title,
            artist=args.artist,
            cover=args.cover,
            art=args.art,
            score=args.score,
            cue=args.cue,
            excerpt=args.excerpt,
            draft_id=args.draft_id,
            nine=args.nine,
            original=args.original,
        )
    except FileExistsError:
        parser.error("文件已存在，请用 -o 指定新的 HTML 文件名。")
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    main()
