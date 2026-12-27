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


def export_name(title: str) -> str:
    """One portable component for both the directory and the note stem."""
    text = hwlib.sanitize_project_name(title)
    text = re.sub(r"(?i)(?:\.md)+$", "", text).strip(" .")
    text = re.sub(r"[\[\]#^]", "-", text).strip()
    if not text or not text.strip("-"):
        text = "手写笔记"
    if text.casefold() == "work" or re.match(r"(?i)^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]) *(?:\.|$)", text):
        text = "笔记-" + text
    return _fit(text, "")


def _fit(text: str, suffix: str) -> str:
    """Keep room for collisions and .md on UTF-8 and UTF-16 file systems."""
    raw = text[:80-len(suffix)].encode("utf-8")[:240-len(suffix)]
    base = raw.decode("utf-8", "ignore").rstrip(" .")
    return base + suffix


def numbered_name(base: str, index: int) -> str:
    return _fit(base, f" ({index})")


def figure_name(page: int, order: int) -> str:
    return f"p{page:03d}-{order:02d}.png"


def release_paths(work: Path, manifest: dict) -> tuple[Path, Path]:
    """Never follow an arbitrary path supplied by a mutable manifest."""
    name = manifest.get("output_name") if isinstance(manifest, dict) else None
    if (not isinstance(name, str) or not name or export_name(name) != name
            or manifest.get("source_note") != name + ".md"):
        raise ValueError("交付清单中的目录或正文名称无效")
    folder = work.resolve() / name
    note = folder / manifest["source_note"]
    if folder.resolve() != folder or note.resolve() != note:
        raise ValueError("交付目录和正文不可使用链接")
    return folder, note


def verify_export(work: Path, manifest: dict) -> None:
    """Check the whole published tree, including new, deleted and renamed files."""
    folder, note = release_paths(work, manifest)
    if not note.is_file() or sha256_file(note) != manifest.get("md_sha256"):
        raise ValueError(f"{note.name} does not match md_sha256")
    expected = {note.name, "figures"}
    if manifest.get("json_files"):
        expected.add("json")
    if {p.name for p in folder.iterdir()} != expected:
        raise ValueError("交付目录内的文件发生了变化")
    for name, key in (("figures", "figures"), ("json", "json_files")):
        if name not in expected:
            continue
        root = folder / name
        if not root.is_dir() or root.resolve() != root:
            raise ValueError(f"无效的目录 {root}")
        files = {}
        for path in root.iterdir():
            if path.resolve() != path or not path.is_file():
                raise ValueError(f"无效的交付文件 {path}")
            files[path.name] = sha256_file(path)
        if files != manifest.get(key):
            raise ValueError(f"{name} 与交付清单不符")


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
        hwlib.fail(f"expected {expected} consecutive page markers in Markdown")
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
