#!/usr/bin/env python3
"""Assemble page transcripts into draft/note.md and collect open questions.

Usage:
    python assemble.py --work <project> [--title "..."] [--force]

Every page in pages/pages.json must have a transcript:
transcripts/page-NNN.doc.json for JSON projects, or page-NNN.md with a first line of <!-- page:N -->.
Optional transcripts/page-NNN.json carries {"page": N, "confidence": 0.9}.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hwlib  # noqa: E402
import styles
import document

FRAGMENT_RE = re.compile(r"page-(\d{3,})\.(?:md|doc\.json)")


def fragment_paths(folder):
    return sorted([*folder.glob("page-*.md"), *folder.glob("page-*.doc.json")])


def page_format(work):
    mode = hwlib.read_json(work / hwlib.PROJECT_MARKER, {}).get("transcript_format", "md")
    if mode not in ("json", "md"):
        raise ValueError("未知项目源稿格式")
    return mode


def check_format(path, mode):
    if path.name.endswith(".doc.json") != (mode == "json"):
        raise ValueError(f"{path.name} 与项目 {mode} 格式不符，勿混用两种源稿")

MARKER_RE = re.compile(r"<!--\s*page:\s*(\d+)\s*-->")


def read_fragment(path: Path, expected_page: int) -> dict:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        hwlib.fail(f"cannot read fragment {path}: {exc}")
    lines = text.splitlines()
    first = lines[0].strip() if lines else ""
    match = MARKER_RE.fullmatch(first)
    if not match:
        hwlib.fail(f"{path.name}: first line must be <!-- page:N -->")
    marker_page = int(match.group(1))
    if marker_page != expected_page:
        hwlib.fail(f"{path.name}: marker says page {marker_page}, filename says page {expected_page}")
    body = "\n".join(lines[1:]).strip()

    confidence = None
    meta_path = path.with_suffix(".json")
    if meta_path.exists():
        meta = hwlib.read_json(meta_path, {})
        if not isinstance(meta, dict):
            hwlib.fail(f"{meta_path.name}: expected a JSON object")
        if meta.get("page") not in (None, expected_page):
            hwlib.fail(f"{meta_path.name}: page {meta.get('page')} does not match page {expected_page}")
        value = meta.get("confidence")
        if value is not None:
            try:
                confidence = float(value)
            except (TypeError, ValueError):
                hwlib.fail(f"{meta_path.name}: confidence must be a number between 0 and 1")
            if not 0 <= confidence <= 1:
                hwlib.fail(f"{meta_path.name}: confidence must be between 0 and 1")
    return {"page": expected_page, "path": path, "body": body, "confidence": confidence}


def collect_questions(fragment: dict) -> list[dict]:
    page = fragment["page"]
    questions: list[dict] = []
    text = hwlib.mask_code(fragment["body"])
    for match in re.finditer(r"\*\*\?([^*]*)\*\*", text):
        questions.append({"page": page, "kind": "unclear", "text": match.group(1).strip()})
    for match in re.finditer(r"<!--\s*原读法[:：]\s*(.*?)\s*-->", text, flags=re.S):
        questions.append({"page": page, "kind": "edit", "text": match.group(1).strip()})
    for match in re.finditer(r"<!--\s*存疑[:：]\s*(.*?)\s*-->", text, flags=re.S):
        questions.append({"page": page, "kind": "doubt", "text": match.group(1).strip()})
    for match in re.finditer(r"【[^】\n]{0,30}(?:待核|待补|略去)[^】\n]*】", text):
        questions.append({"page": page, "kind": "doubt", "text": match[0]})
    confidence = fragment["confidence"]
    if confidence is not None and confidence < 0.8:
        questions.append({"page": page, "kind": "low-confidence", "text": f"confidence={confidence:g}"})
    return questions


def safe_question_text(value: str) -> str:
    return " ".join(value.replace("`", "'").split())


def questions_text(questions: list[dict]) -> str:
    question_lines = ["# 待确认", ""]
    for item in questions:
        snippet = f"：`{safe_question_text(item['text'])}`" if item["text"] else ""
        question_lines.append(f"- **p{item['page']}** {item['kind']}{snippet}")
    if not questions:
        question_lines.append("（无）")
    return "\n".join(question_lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--title", default=None)
    ap.add_argument("--style", type=Path, help="override project style.json for this build")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    work = hwlib.workdir(args.work, required=True)
    hwlib.require_project(work)
    pages_json = work / hwlib.DIRS["pages"] / "pages.json"
    page_data = hwlib.read_json(pages_json, None)
    if not isinstance(page_data, dict) or not isinstance(page_data.get("pages"), list):
        hwlib.fail(f"missing or invalid {pages_json}; run ingest.py first")
    expected = []
    for item in page_data["pages"]:
        try:
            expected.append(int(item["page"]))
        except (KeyError, TypeError, ValueError):
            hwlib.fail(f"invalid page entry in {pages_json}")
    if expected != list(range(1, len(expected) + 1)):
        hwlib.fail(f"pages.json must contain pages 1..N in order; got {expected}")
    if not expected:
        hwlib.fail("pages.json has no pages")

    for page in expected:
        image = work / hwlib.DIRS["pages"] / f"page-{page:03d}.png"
        if not image.is_file():
            hwlib.fail(f"missing page image: {image}")

    fragments: dict[int, dict] = {}
    try:
        mode = page_format(work)
    except ValueError as exc:
        hwlib.fail(str(exc))
    for path in fragment_paths(work / hwlib.DIRS["transcripts"]):
        match = FRAGMENT_RE.fullmatch(path.name)
        if not match:
            hwlib.fail(f"unexpected transcript name: {path.name} (expected page-NNN.md)")
        page = int(match.group(1))
        if page in fragments:
            hwlib.fail(f"duplicate transcript for page {page}")
        try:
            check_format(path, mode)
            if mode == "json":
                doc = document.read_page(path, page)
                fragments[page] = dict(doc, path=path)
            else:
                fragments[page] = read_fragment(path, page)
        except (OSError, ValueError) as exc:
            hwlib.fail(f"{path.name}: {exc}")

    missing = [page for page in expected if page not in fragments]
    extra = sorted(set(fragments) - set(expected))
    if missing or extra:
        parts = []
        if missing:
            parts.append("missing pages: " + ", ".join(str(page) for page in missing))
        if extra:
            parts.append("unexpected pages: " + ", ".join(str(page) for page in extra))
        hwlib.fail("; ".join(parts))

    config = args.style or work / "style.json"
    notices = []
    context = str(config)
    try:
        style = styles.profile(json.loads(config.read_text(encoding="utf-8-sig")) if args.style or config.exists() else {})
        for page, fragment in fragments.items():
            context = f"page {page}"
            if mode == "json":
                result = document.Page(fragment["blocks"], style, page)
                fragment["result"] = result
                fragment["body"], hints = result.markdown, result.warnings
            else:
                fragment["body"], hints = styles.render(fragment["body"], style)
            notices.extend(f"p{page} {hint}" for hint in hints)
    except (OSError, ValueError) as exc:
        hwlib.fail(f"style / {context}: {exc}")

    draft = work / hwlib.DIRS["draft"]
    draft.mkdir(parents=True, exist_ok=True)
    checks = work / hwlib.DIRS["checks"]
    checks.mkdir(parents=True, exist_ok=True)
    note = draft / "note.md"
    manifest_path = draft / "manifest.json"
    old_manifest = hwlib.read_json(manifest_path, {}) or {}
    if note.exists() and not args.force:
        hwlib.fail(f"{note} already exists; use --force to regenerate (a backup is kept)")

    if mode == "json":
        try:
            for fragment in fragments.values():
                fragment["result"].materialize(work)
        except (OSError, ValueError) as exc:
            hwlib.fail(f"裁图失败 {exc}")

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    if note.exists() or manifest_path.exists():
        backup = draft / "backups" / stamp
        backup.mkdir(parents=True, exist_ok=True)
        if note.exists():
            shutil.copy2(note, backup / "note.md")
        if manifest_path.exists():
            shutil.copy2(manifest_path, backup / "manifest.json")

    ordered = [fragments[page] for page in expected]
    page_texts = []
    for fragment in ordered:
        page_text = f"<!-- page:{fragment['page']} -->"
        if fragment["body"]:
            page_text += "\n\n" + fragment["body"]
        page_texts.append(page_text)
    markdown = "\n\n".join(page_texts) + "\n"
    hwlib.write_text(note, markdown)
    hwlib.write_json(checks / "style.json", {"profile": style, "warnings": notices})

    questions: list[dict] = []
    for fragment in ordered:
        questions.extend(collect_questions(fragment))

    hwlib.write_text(checks / "questions.md", questions_text(questions))

    title = args.title or old_manifest.get("title") or "手写笔记"
    manifest = {
        "title": title,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source_note": (Path(hwlib.DIRS["draft"]) / "note.md").as_posix(),
        "pages": len(expected),
        "fragments": [
            {
                "page": fragment["page"],
                "file": fragment["path"].relative_to(work).as_posix(),
                "confidence": fragment["confidence"],
            }
            for fragment in ordered
        ],
        "open_questions": len(questions),
    }
    hwlib.write_json(manifest_path, manifest)
    print(
        json.dumps(
            {
                "project": str(work),
                "draft": str(note),
                "pages": len(expected),
                "questions": len(questions),
                "style_warnings": notices,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
