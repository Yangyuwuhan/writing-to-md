#!/usr/bin/env python3
"""Validate draft/note.md as portable Markdown + LaTeX math.

Usage:
    python mdcheck.py --work <project>

Writes checks/mdcheck.json.  Exit code 1 means errors; warnings do not change
the exit code.  Code samples and inline code are ignored by syntax checks.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hwlib  # noqa: E402
from table_sources import flowchart
from html_tables import PALETTE, SPAN_RE, check_tables  # noqa: E402

RAW_BLACKLIST = [
    "\\input", "\\include", "\\includegraphics", "\\openin", "\\openout",
    "\\write", "\\immediate", "\\catcode", "\\usepackage", "\\documentclass",
    "\\newcommand", "\\renewcommand", "\\def", "\\let", "\\csname", "\\special",
]
CODE_SPAN_RE = re.compile(r"(`+).*?\1")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
PAGE_LINE_RE = re.compile(r"^\s*<!--\s*page:\s*(\d+)\s*-->\s*$")
DELIM_RE = re.compile(r"^\|?\s*:?-{1,}:?\s*(?:\|\s*:?-{1,}:?\s*)*\|?$")
KNOWN_HTML_RE = re.compile(
    r"</?(?:style|font|table|tr|td|th|thead|tbody|tfoot|caption|col|colgroup|div|"
    r"mark|u|br|img|section|sup|sub|p|a|b|i|em|strong|ul|ol|li|h[1-6]|blockquote|"
    r"pre|code|figure|figcaption|video|audio|iframe|script|link|meta)(?=[\s/>])[^<>]*>",
    re.I,
)
CALLOUT_RE = re.compile(r">\s*\[!(TIP|NOTE|IMPORTANT|WARNING|CAUTION)\]")


# Mask only complete math spans. A comparison may otherwise look like an
# opening tag that ends at a greater-than sign in a later formula.
MATH_SPAN = re.compile(r"(?<![\\$])(?:\$\$(?:(?!\$\$).)+?(?<!\\)\$\$|\$(?!\$)(?:\\\$|[^$\n])+(?<!\\)\$)(?!\$)", re.S)


def outside_math(text):
    return MATH_SPAN.sub(" ", text)


def strip_prefix(line: str) -> str:
    return re.sub(r"^\s*(?:>\s*)*", "", line).strip()


def trailing_escaped(text: str) -> bool:
    count = 0
    for char in reversed(text):
        if char != "\\":
            break
        count += 1
    return count % 2 == 1


def cell_count(line: str) -> int:
    text = strip_prefix(line)
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not trailing_escaped(text):
        text = text[:-1]
    cells, escaped = 1, False
    for char in text:
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "|":
            cells += 1
    return cells


def scan_code(lines: list[str]) -> tuple[list[str], list[tuple[int, str]]]:
    """Mask fenced blocks and inline code, retaining line count."""
    masked: list[str] = []
    fences: list[tuple[int, str]] = []
    fence_char = ""
    fence_len = 0
    in_fence = False
    for index, line in enumerate(lines):
        stripped = strip_prefix(line).lstrip()
        if in_fence:
            match = re.match(r"^(`{3,}|~{3,})\s*$", stripped)
            if match and match.group(1)[0] == fence_char and len(match.group(1)) >= fence_len:
                in_fence = False
            masked.append("")
            continue
        opening = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
        if opening:
            fence_char = opening.group(1)[0]
            fence_len = len(opening.group(1))
            fences.append((index, opening.group(2).strip()))
            in_fence = True
            masked.append("")
            continue
        masked.append(CODE_SPAN_RE.sub("", line))
    return masked, fences


def code_masked(text: str) -> str:
    return "\n".join(scan_code(text.splitlines())[0])


def table_errors(lines: list[str], errors: list[dict]) -> None:
    comment_free = [COMMENT_RE.sub("", line) for line in lines]
    for index, line in enumerate(comment_free):
        if "|" not in line or not DELIM_RE.fullmatch(strip_prefix(line)):
            continue
        if index == 0:
            continue
        header = strip_prefix(comment_free[index - 1])
        if "|" not in header:
            continue
        width = cell_count(header)
        delimiter_width = cell_count(line)
        if delimiter_width != width:
            errors.append(
                {
                    "code": "table-width",
                    "message": f"line {index + 1}: separator has {delimiter_width} cols, header has {width}",
                }
            )
        row = index + 1
        while row < len(comment_free):
            candidate = comment_free[row]
            if not candidate.strip():
                break
            if "|" not in candidate:
                break
            got = cell_count(candidate)
            if got != width:
                errors.append(
                    {"code": "table-width", "message": f"line {row + 1}: {got} cols, header has {width}"}
                )
            row += 1


def math_warnings(text: str) -> list[str]:
    warnings: list[str] = []
    for block in re.split(r"\n\s*\n", text):
        cleaned = re.sub(r"\\\$", "", block)
        if cleaned.count("$") % 2:
            warnings.append("math-unpaired: a paragraph has an odd number of unescaped $")
    return warnings


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    args = ap.parse_args()

    work = hwlib.workdir(args.work, required=True)
    hwlib.require_project(work)
    note = work / hwlib.DIRS["draft"] / "note.md"
    if not note.is_file():
        hwlib.fail(f"note not found: {note}; run assemble.py first")

    errors: list[dict] = []
    warnings: list[dict] = []
    raw = note.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        errors.append({"code": "bom", "message": "note.md must not start with a UTF-8 BOM"})
    if b"\r\n" in raw or b"\r" in raw:
        errors.append({"code": "crlf", "message": "note.md must use LF line endings"})
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        errors.append({"code": "encoding", "message": f"note.md is not UTF-8: {exc}"})
        text = raw.decode("utf-8", errors="replace")
    if text.startswith("\ufeff"):
        text = text.lstrip("\ufeff")
    if not text.endswith("\n"):
        errors.append({"code": "final-newline", "message": "note.md must end with exactly one newline"})
    elif text.endswith("\n\n"):
        errors.append({"code": "final-newline", "message": "note.md has extra blank lines at the end"})
    for index, line in enumerate(text.splitlines()):
        if line.endswith((" ", "\t")):
            errors.append(
                {"code": "trailing-space", "message": f"line {index + 1}: trailing whitespace"}
            )
            break

    lines = text.splitlines()
    masked, fences = scan_code(lines)
    for index, info in fences:
        if info and info.split()[0].lower() == "mermaid":
            opening = re.match(r"(`{3,}|~{3,})", strip_prefix(lines[index]))[0]
            code = []
            for line in lines[index+1:]:
                if re.fullmatch(opening + opening[0] + "*", strip_prefix(line)):
                    try:
                        flowchart("\n".join(code).strip())
                    except ValueError as exc:
                        errors.append({"code":"mermaid", "message":str(exc)})
                    break
                code.append(strip_prefix(line))
            else:
                errors.append({"code":"mermaid", "message":"流程图代码块未闭合"})
    body = COMMENT_RE.sub(lambda match: "\n" * match[0].count("\n"), "\n".join(masked))
    outside_tables = check_tables(body, lines, errors)

    markers: list[tuple[int, int]] = []
    for index, line in enumerate(masked):
        match = PAGE_LINE_RE.fullmatch(line)
        if match:
            markers.append((index, int(match.group(1))))
    numbers = [number for _, number in markers]
    if not numbers:
        errors.append({"code": "no-pages", "message": "no <!-- page:N --> marker"})
    else:
        first_nonempty = next((index for index, line in enumerate(lines) if line.strip()), None)
        if first_nonempty != markers[0][0]:
            errors.append(
                {
                    "code": "page-anchor-first",
                    "message": f"line {markers[0][0] + 1}: page marker must be the first line",
                }
            )
        if numbers != sorted(numbers) or len(set(numbers)) != len(numbers):
            errors.append({"code": "page-order", "message": f"page markers are not unique and increasing: {numbers}"})
        if numbers and numbers[0] != 1:
            errors.append({"code": "page-start", "message": f"page numbering must start at 1, got {numbers[0]}"})
        expected_numbers = list(range(1, len(numbers) + 1))
        if numbers != expected_numbers:
            errors.append({"code": "page-gap", "message": f"page markers are not continuous: {numbers}"})

    pages_json = work / hwlib.DIRS["pages"] / "pages.json"
    expected_pages = None
    if pages_json.exists():
        data = hwlib.read_json(pages_json, {}) or {}
        if isinstance(data.get("pages"), list):
            expected_pages = len(data["pages"])
            if numbers and expected_pages != len(numbers):
                errors.append(
                    {
                        "code": "page-count",
                        "message": f"note has {len(numbers)} pages, pages.json has {expected_pages}",
                    }
                )
    else:
        warnings.append({"code": "pages-json-missing", "message": "pages/pages.json not found; page count not checked"})

    if text.startswith("---"):
        errors.append({"code": "yaml", "message": "YAML frontmatter is not part of the deliverable"})
    if re.search(r"^\s*(?:>\s*)*:::", body, re.M):
        errors.append({"code": "pandoc-div", "message": 'found ":::" fenced div; use portable Markdown'})
    # A TeX color argument such as {#C00000} is not a Pandoc identifier.
    attr_body = re.sub(r"\\textcolor\{#[0-9a-fA-F]{6}\}(?=\{)", "", body)
    if re.search(r"(?<!\\)\{[.#][A-Za-z][^}]*\}", attr_body):
        errors.append({"code": "pandoc-attr", "message": "found attribute syntax {...}; use plain Markdown"})
    if KNOWN_HTML_RE.search(outside_math("\n".join(outside_tables))):
        errors.append({"code": "html-tag", "message": "use a color span or a standalone supported HTML table"})
    if re.search(r"^\s*\+[-=+]{2,}\+\s*$", body, re.M):
        errors.append({"code": "grid-table", "message": "grid tables are not supported; use a pipe table or a supported HTML table"})
    if re.search(r"\\begin\s*\{tikzpicture\}|\\tikz\b|\\draw\b", body):
        errors.append({"code": "tikz", "message": "TikZ drawings are not part of the deliverable"})

    opens = len(re.findall(r"<span\b", body))
    closes = body.count("</span>")
    if opens != closes:
        errors.append({"code": "unbalanced-span", "message": f"{opens} <span> vs {closes} </span>"})
    for color in SPAN_RE.findall(body):
        if color.upper() not in PALETTE:
            errors.append({"code": "bad-color", "message": f"#{color} not in palette"})
            break
    depth = 0
    for tag in re.findall(r"</?span\b[^>]*>", body):
        if tag.startswith("</"):
            depth = max(0, depth - 1)
        else:
            if depth:
                errors.append({"code": "nested-span", "message": "nested <span> is not allowed"})
                break
            depth += 1
    for tag in re.findall(r"<span\b[^>]*>", body):
        if not SPAN_RE.fullmatch(tag):
            errors.append({"code": "bad-span", "message": f"unsupported span form: {tag[:60]}"})
            break

    for index, line in enumerate(masked):
        clean = COMMENT_RE.sub("", line)
        if "[!" in clean and not CALLOUT_RE.fullmatch(clean.strip()):
            errors.append(
                {
                    "code": "bad-callout",
                    "message": f"line {index + 1}: callout must be > [!TYPE] on its own line",
                }
            )
        for command in RAW_BLACKLIST:
            if command in clean:
                errors.append(
                    {"code": "blacklisted-command", "message": f"line {index + 1}: {command} outside code"}
                )
                break
        if re.match(r"^\s*\d+\.\s", clean) and not re.match(r"^\s*\d+\\\.", clean):
            warnings.append(
                {
                    "code": "line-number",
                    "page": next((p for i, p in reversed(markers) if i <= index), None),
                    "message": f"line {index + 1}: line-start number may render as a list; escape it if it is a problem number",
                }
            )

    for target in hwlib.iter_image_links(body):
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", target) or target.startswith("/"):
            errors.append({"code": "external-image", "message": f"use a local relative image: {target}"})
            continue
        if not target.startswith("figures/") or ".." in Path(target).parts:
            errors.append(
                {"code": "image-outside-figures", "message": f"image must be under draft/figures: {target}"}
            )
            continue
        path = (note.parent / target).resolve()
        if not hwlib.is_within(path, (note.parent / "figures").resolve()):
            errors.append(
                {"code": "image-outside-figures", "message": f"image escapes draft/figures: {target}"}
            )
        elif not path.exists():
            errors.append({"code": "missing-image", "message": f"image not found: {target}"})
        elif not path.is_file():
            errors.append({"code": "image-not-file", "message": f"image is not a file: {target}"})

    table_errors(outside_tables, errors)
    clean_lines = body.split("\n")
    regions = markers or [(0, None)]
    for (offset, page), (end, _) in zip(regions, regions[1:] + [(len(clean_lines), None)]):
        for warning in math_warnings("\n".join(clean_lines[offset:end])):
            warnings.append({"code": "math-unpaired", "page": page, "message": warning})

    report = {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "pages": len(numbers),
        "expected_pages": expected_pages,
        "file": str(note),
    }
    output = work / hwlib.DIRS["checks"] / "mdcheck.json"
    hwlib.write_json(output, report)
    print(
        f"pages={report['pages']} errors={len(errors)} warnings={len(warnings)} -> {output}"
    )
    for error in errors:
        print(f"  [{error['code']}] {error['message']}")
    for warning in warnings:
        print(f"  [warn:{warning['code']}] {warning['message']}")
    raise SystemExit(0 if not errors else 1)


if __name__ == "__main__":
    main()
