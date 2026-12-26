"""Shared helpers for writing-to-md.

Every script is a small CLI that reads one project directory and writes into it.
A project is self-describing: ``project.json`` marks it and the subdirectories
are named after their role (input, pages, transcripts, draft, checks, final).
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import NoReturn

SKILL_DIR = Path(__file__).resolve().parent.parent
ASSETS = SKILL_DIR / "assets"

DIRS = {
    "input": "input",
    "pages": "pages",
    "transcripts": "transcripts",
    "draft": "draft",
    "checks": "checks",
    "final": "final",
}
PROJECT_MARKER = "project.json"
PAGE_RE = re.compile(r"<!--\s*page:\s*(\d+)\s*-->")
CODE_SPAN_RE = re.compile(r"(`+).*?\1")
IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\n]+)\)")


def workdir(value: str | None, *, required: bool = False) -> Path:
    """Resolve --work, or return the current directory when it is optional."""
    if value:
        return Path(value).expanduser().resolve()
    if required:
        fail("--work is required (use the project path printed by ingest.py)")
    return Path.cwd()


def project_dirs(work: Path, *, final: bool = False) -> dict[str, Path]:
    paths = {name: work / dirname for name, dirname in DIRS.items()}
    if not final:
        paths.pop("final")
    return paths


def ensure_project_dirs(work: Path, *, final: bool = False) -> None:
    for path in project_dirs(work, final=final).values():
        path.mkdir(parents=True, exist_ok=True)
    (work / DIRS["draft"] / "figures").mkdir(parents=True, exist_ok=True)


def sanitize_project_name(value: str) -> str:
    """Turn a source name into a portable, readable single path segment."""
    text = unicodedata.normalize("NFC", value or "")
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    text = re.sub(r'[/\\:*?"<>|]', "-", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    if not text:
        text = "transcription"
    if text.upper() in {"CON", "PRN", "AUX", "NUL"} or re.fullmatch(r"COM[1-9]|LPT[1-9]", text.upper()):
        text = f"{text}-notes"
    return text[:80].rstrip(" .") or "transcription"


def project_base_name(source: Path | None, name: str | None = None) -> str:
    if name:
        return sanitize_project_name(name)
    if source is not None:
        return sanitize_project_name(source.stem if source.is_file() else source.name)
    return "transcription"


def create_project(root: Path, base: str, source: Path) -> Path:
    """Create a new project, adding ``(1)``, ``(2)`` ... when the name exists."""
    root = Path(root).expanduser().resolve()
    try:
        root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        fail(f"cannot create project root {root}: {exc}")
    if not root.is_dir():
        fail(f"project root is not a directory: {root}")

    base = sanitize_project_name(base)
    index = 0
    while True:
        name = base if index == 0 else f"{base} ({index})"
        candidate = root / name
        try:
            candidate.mkdir()
        except FileExistsError:
            index += 1
            continue
        except OSError as exc:
            fail(f"cannot create project {candidate}: {exc}")
        break

    ensure_project_dirs(candidate)
    write_json(
        candidate / PROJECT_MARKER,
        {
            "name": candidate.name,
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "source": str(source.expanduser().resolve()),
        },
    )
    return candidate


def require_project(work: Path) -> None:
    if not work.exists():
        fail(f"project not found: {work}; run ingest.py first")
    if not work.is_dir():
        fail(f"project path is not a directory: {work}")
    if not (work / PROJECT_MARKER).is_file():
        fail(f"not a writing-to-md project (missing {PROJECT_MARKER}): {work}")


def natural_sort_key(path: Path) -> tuple:
    """Sort page-2 before page-10 while keeping names readable."""
    parts = re.split(r"(\d+)", path.name.casefold())
    return tuple((0, int(part)) if part.isdigit() else (1, part) for part in parts if part)


def read_json(path: Path, default=None):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        fail(f"cannot read JSON {path}: {exc}")
    return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        fail(f"cannot read text {path}: {exc}")
    return ""


def write_text(path: Path, text: str) -> None:
    """Write UTF-8/LF through a temporary sibling, then replace atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        with tmp.open("w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        tmp.replace(path)
    except OSError as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        fail(f"cannot write {path}: {exc}")


def fail(message: str, code: int = 2) -> NoReturn:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(code)


def parse_pages(text: str) -> list[int]:
    """Return page numbers from page markers, in document order."""
    return [int(match) for match in PAGE_RE.findall(text)]


def is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def strip_prefix(line: str) -> str:
    return re.sub(r"^\s*(?:>\s*)*", "", line).strip()


def scan_code(lines: list[str], *, preserve_offsets: bool = False) -> tuple[list[str], list[tuple[int, str, int | None]]]:
    """Mask code and record each (opening line, info, closing line) span."""
    masked: list[str] = []
    fences: list[tuple[int, str, int | None]] = []
    fence = ""
    blank = (lambda value: " " * len(value)) if preserve_offsets else (lambda value: "")
    for index, line in enumerate(lines):
        stripped = strip_prefix(line)
        if fence:
            if stripped.startswith(fence) and not stripped.strip(fence[0]):
                fences.append((start, info, index))
                fence = ""
            masked.append(blank(line))
            continue
        opening = re.match(r"^(`{3,}|~{3,})(.*)$", stripped)
        if opening:
            fence = opening.group(1)
            start, info = index, opening.group(2).strip()
            masked.append(blank(line))
            continue
        # Keep an edge cell containing only inline code from looking empty.
        masked.append(CODE_SPAN_RE.sub(lambda m: blank(m[0]) if preserve_offsets else "x", line))
    if fence:
        fences.append((start, info, None))
    return masked, fences


def mask_code(text: str, *, preserve_offsets: bool = False) -> str:
    """Mask fenced blocks and inline code, optionally retaining character offsets."""
    lines = text.split("\n") if preserve_offsets else text.splitlines()
    masked, _ = scan_code(lines, preserve_offsets=preserve_offsets)
    return "\n".join(masked)


def iter_image_links(text: str) -> list[str]:
    """Image targets outside fenced blocks and inline code, in document order."""
    return [match.group(1).strip() for match in IMAGE_RE.finditer(mask_code(text))]


def human_bytes(size: int) -> str:
    value = float(size)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"


def selected(spec, count):
    pages = set()
    for token in spec.split(","):
        match = re.fullmatch(r"(\d+)(?:-(\d+))?", token.strip())
        if not match or not 1 <= int(match[1]) <= int(match[2] or match[1]) <= count:
            raise ValueError(f"页码范围无效 {token}，应为 1 至 {count} 间的页码，例如 1,3-5")
        pages.update(range(int(match[1]), int(match[2] or match[1])+1))
    return sorted(pages)
