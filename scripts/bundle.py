"""Shared file and metadata helpers for released note bundles."""
from __future__ import annotations

import hashlib
import re
from collections.abc import Iterator
from pathlib import Path

import hwlib

PAGE_MARKER = re.compile(r"<!--\s*page:\s*(\d+)\s*-->")
COMMENT = re.compile(r"<!--.*?-->", re.S)
FOOTNOTE_ID = r"\[\^([^\s\[\]]+)\]"
# An odd number of backslashes escapes the opening bracket.
FOOTNOTE = re.compile(r"(?<!\\)(?:\\\\)*" + FOOTNOTE_ID)
DEFINITION = re.compile(r"^ {0,3}" + FOOTNOTE_ID + ":", re.M)


def sha256_file(path: Path) -> str:
    with path.open("rb") as handle:
        digest = hashlib.sha256()
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def inline_text(value: str) -> str:
    text = " ".join(value.split())
    return re.sub(r"([\\`*_\[\]<>#&])", r"\\\1", text)


def entry_text(manifest: dict, images: int) -> str:
    title = inline_text(manifest["title"])
    sources = dict.fromkeys(item["file"] for item in manifest["original_inputs"] if "file" in item)
    source_text = "、".join(inline_text(name) for name in sources) or "未记录"
    status = "格式检查通过" if manifest["released"] else "待修正"
    return (
        f"# {title}\n\n"
        "- [打开正文](note.md)\n"
        "- [查看审核说明](review.md)\n\n"
        f"- 页数：{manifest['pages']}\n"
        f"- 图片：{images} 个\n"
        f"- 来源：{source_text}\n"
        f"- 交付状态：{status}\n"
        f"- 待核对事项：{manifest['open_questions']} 项\n"
    )


def visible_markdown(text: str) -> str:
    """Mask code and comments without changing the positions of Markdown tokens."""
    masked = hwlib.mask_code(text, preserve_offsets=True)
    return COMMENT.sub(lambda match: re.sub(r"[^\n]", " ", match[0]), masked)


def math_spans(visible: str) -> Iterator[tuple[int, int]]:
    """Yield complete $ and $$ spans in visible Markdown, including delimiters."""
    delimiter = ""
    # Consume escapes in pairs, so \$ is literal but \\ before $ ends a math row.
    for token in re.finditer(r"\\.|\$+|\n", visible):
        value = token[0]
        if value == "\n" and delimiter == "$":
            delimiter = ""
        elif value in ("$", "$$"):
            if value == delimiter:
                yield start, token.end()
                delimiter = ""
            elif not delimiter or value == "$$":
                start, delimiter = token.start(), value


def footnote_refs(visible: str) -> list[str]:
    """Return references, including nested ones, but not definition labels."""
    definitions = {match.start(1) for match in DEFINITION.finditer(visible)}
    return [match[1] for match in FOOTNOTE.finditer(visible) if match.start(1) not in definitions]


def page_bodies(text: str, expected: int) -> list[str]:
    masked = hwlib.mask_code(text, preserve_offsets=True)
    anchors = []
    for comment in COMMENT.finditer(masked):
        match = PAGE_MARKER.fullmatch(comment[0])
        if match and re.fullmatch(r"[ \t]*", text[text.rfind("\n", 0, comment.start()) + 1:comment.start()]):
            end = text.find("\n", comment.end())
            end = end if end != -1 else len(text)
            if not text[comment.end():end].strip():
                anchors.append((int(match[1]), comment.start(), end))
    if [number for number, _, _ in anchors] != list(range(1, expected + 1)):
        hwlib.fail(f"expected {expected} consecutive page markers in note.md")
    return [
        text[end:anchors[index + 1][1] if index + 1 < len(anchors) else len(text)].strip("\n")
        for index, (_, _, end) in enumerate(anchors)
    ]


def figure_file(bundle: Path, target: str) -> Path:
    parts = target.split("/")
    if parts[0] != "figures" or len(parts) < 2 or any(part in {"", ".", ".."} for part in parts):
        hwlib.fail(f"{bundle}: invalid figure link: {target}")
    if any(char in target for char in "\\:\0"):
        hwlib.fail(f"{bundle}: invalid figure link: {target}")
    path = bundle.joinpath(*parts)
    linked = any(bundle.joinpath(*parts[:index]).is_symlink() for index in range(1, len(parts) + 1))
    if not path.is_file() or linked or not hwlib.is_within(path, bundle):
        hwlib.fail(f"{bundle}: missing or linked figure: {target}")
    return path


def replace_ranges(text: str, edits: list[tuple[int, int, str]]) -> str:
    for start, end, replacement in sorted(edits, reverse=True):
        text = text[:start] + replacement + text[end:]
    return text
