"""用完整原评直接交稿，也可按需另存精修稿。"""

import argparse
from hashlib import sha256
from pathlib import Path
import re
import shlex
import sys


HERE = Path(__file__).resolve().parent
STEPS = HERE / "after_submit"


def shell_quote(path):
    if sys.platform != "win32":
        return shlex.quote(str(path))
    return "'" + str(path).replace("'", "''") + "'"


def python_command():
    if sys.platform == "win32":
        return "python"
    if sys.prefix != sys.base_prefix:
        return shell_quote(sys.executable)
    return "python3"


def check_song(text):
    """Check new song reviews before layout without changing an existing essay."""
    from markdown_it import MarkdownIt
    from after_submit.publish import DIMENSIONS, clean, plain, section_name

    tokens = MarkdownIt("commonmark", {"html": False}).enable("table").parse(text)
    names, counts = [], {}
    current = None
    size = 0
    for i, token in enumerate(tokens):
        if token.type != "inline":
            continue
        line = plain(token)
        previous = tokens[i - 1]
        if previous.type == "heading_open":
            if previous.tag == "h2" and not previous.level:
                current = section_name(clean(line))
                # Accept the old closing heading without changing the draft or its ID.
                if current == "审美评价":
                    current = DIMENSIONS[-1]
                if current in DIMENSIONS:
                    names.append(current)
                    counts[current] = 0
            continue
        # Count Han characters and runs of other letters/digits, not Markdown or link targets.
        units = len(re.findall(r"[\u3400-\u9fff]|[^\W_\u3400-\u9fff]+", line))
        size += units
        if current in counts:
            counts[current] += units

    issues = []
    if not 1800 <= size <= 3000:
        issues.append(f"正文约 {size} 字，默认要求 1800–3000 字")
    missing = [name for name in DIMENSIONS if name not in counts]
    empty = [name for name in names if not counts[name]]
    if missing:
        issues.append("缺少二级标题（##）：" + "、".join(missing))
    if empty:
        issues.append("以下小节缺少正文：" + "、".join(empty))
    if not missing and tuple(names) != DIMENSIONS:
        issues.append("九个维度请依次各写一节：" + "、".join(DIMENSIONS))
    if issues:
        raise ValueError("。".join(issues) + "。原文未改动。")


def read_draft(path, *, song=False):
    if path.suffix.lower() != ".md" or not path.is_file():
        raise ValueError("请提供已经保存的 Markdown 文稿路径。")
    data = path.read_bytes()
    text = data.decode("utf-8-sig")
    # Formatting, new headings and line endings alone are not an editorial pass.
    paragraphs = re.sub(r"(?m)^ {0,3}#{1,6}[ \t]+.*$", "", text)
    prose = "".join(c for c in paragraphs if c.isalnum())
    if not prose:
        raise ValueError("尚未收到正文，请先写完文稿。")
    if song:
        check_song(text)
    return sha256(data).hexdigest()[:16], prose


def final_path(source):
    stem = source.stem.removesuffix("-初稿") or "乐评"
    if stem == source.stem:
        stem += "-定稿"
    target = source.with_name(stem + ".md")
    index = 1
    while target.exists() or target.with_suffix(".html").exists():
        index += 1
        target = source.with_name(f"{stem}-{index}.md")
    return target


def editing():
    return (STEPS / "edit.md").read_text(encoding="utf-8").strip()


def delivery(path, draft_id, *, original=False):
    publisher = shell_quote(STEPS / "publish.py")
    command = f"{python_command()} -B -X utf8 {publisher} {shell_quote(path)} --draft-id {draft_id}"
    if original:
        command += " --original"
    instructions = (STEPS / "delivery.md").read_text(encoding="utf-8")
    shell = "powershell" if sys.platform == "win32" else "sh"
    return instructions.replace("{{shell}}", shell).replace("{{command}}", command)


def handoff(source, final=None, source_id=None, as_is=False, edit=False, song=False):
    source = source.absolute()
    original_id, original = read_draft(source, song=song)
    # Keep the old two-stage handoff for explicitly named drafts and in-progress edits.
    if song or as_is or (final is None and not edit and not source.stem.endswith("-初稿")):
        return delivery(source, original_id, original=True)
    if final is None:
        target = final_path(source)
        python = python_command()
        return (
            f"{editing()}\n\n若正文已完整，可用以下命令直接交稿。\n"
            f"{python} -B -X utf8 {shell_quote(HERE / 'finish.py')} {shell_quote(source)} --as-is\n\n"
            f"需要改写时，保留初稿，另存定稿到 {shell_quote(target)}。"
            "\n保存后执行下面的命令，按下一份回执完成交付。\n\n"
            f"{python} -B -X utf8 {shell_quote(HERE / 'finish.py')} {shell_quote(source)} "
            f"--source-id {original_id} --final {shell_quote(target)}"
        )
    if original_id != source_id:
        raise ValueError("初稿与交稿时不符，请核对文件和初稿编号。")
    final = final.absolute()
    final_id, edited = read_draft(final)
    if source.samefile(final) or original == edited:
        raise ValueError("需要另存经过正文编辑的定稿。请保留初稿，再提交定稿。")
    return delivery(final, final_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("review", type=Path, nargs="?", default=Path("review.md"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--text", action="store_true", help="只显示编辑要求，不读写文稿")
    mode.add_argument("--as-is", action="store_true", help="直接用完整原评，含此前对话里的 Reaction")
    mode.add_argument("--song", action="store_true", help="新写单曲，核对 1800–3000 字及九个维度后原样交稿")
    mode.add_argument("--edit", action="store_true", help="另做精修稿，保留原文")
    mode.add_argument("--final", type=Path, help="已另存的定稿路径")
    parser.add_argument("--source-id", help="初次提交的编号，与 --final 一起使用")
    args = parser.parse_args()
    if (args.source_id is None) != (args.final is None):
        parser.error("--source-id 和 --final 须同时提供")
    try:
        if args.text:
            print(editing() + "\n\n直接回复编辑好的全文，不写文件。")
        else:
            print(handoff(args.review, args.final, args.source_id, args.as_is, args.edit, args.song))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
