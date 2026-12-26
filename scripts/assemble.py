#!/usr/bin/env python3
"""Build an anchored draft from current V3 pages and the frozen rule."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
import sys
from uuid import uuid4

sys.dont_write_bytecode = True

import hwlib
import project
from bundle import sha256_file
from revisions import Journal, now


def inputs(work, pages):
    context = {work / p["previous_image"] for p in project.page_index(work)["pages"]
               if (p["previous_image"] or "").startswith("pages/context/")}
    return {path.relative_to(work).as_posix(): sha256_file(path)
            for path in [work / "rule/rule.json", work / "pages/pages.json", work / "project.json",
                         *sorted(context),
                         *(Journal(work, p).path for p in pages),
                         *(work / "pages" / f"page-{p:03d}.png" for p in pages)]}


def previous_title(work):
    for folder in ("draft", "final"):
        try:
            manifest = project.read(work / folder / "manifest.json")
        except (OSError, ValueError):
            continue
        title = manifest.get("title") if isinstance(manifest, dict) else None
        if isinstance(title, str) and title.strip():
            return title.strip()
    return "手写笔记"


def build(work, title=None, requested=None):
    index = project.page_index(work)["pages"]
    expected = range(1, len(index) + 1)
    before = inputs(work, expected)
    status, pages, questions = project.inspect(work, requested)
    if not status["ready"]:
        raise ValueError("项目未通过检查 " + json.dumps(status["issues"], ensure_ascii=False))
    draft = work / "draft"
    fragments, parts = [], []
    for page, (doc, result) in pages.items():
        result.materialize(work)
        parts.append((f"<!-- page:{page} -->\n\n" + result.markdown.strip("\n")).rstrip("\n"))
        info = index[page - 1]
        fragments.append(dict(page=page, file=Journal(work, page).path.name, confidence=doc["confidence"],
                              source=info["source"], source_page=info.get("source_page"),
                              source_index=info["source_index"], continuation=result.continuation))
    if inputs(work, pages) != before:
        raise ValueError("生成草稿期间输入发生变化，请重新提交")
    note = draft / "note.md"
    text = "\n\n".join(parts) + "\n"
    if note.exists() and hwlib.read_text(note) != text:
        backup = draft / "backups" / uuid4().hex
        backup.mkdir(parents=True)
        for name in ("note.md", "manifest.json"):
            if (draft / name).is_file():
                shutil.copy2(draft / name, backup / name)
    hwlib.write_text(note, text)
    manifest = dict(title=(title or "").strip() or previous_title(work), generated_at=now(), source_note="note.md",
                    protocol=3, rule=status["rule"], review_mode=status["review_mode"],
                    pages=len(pages), fragments=fragments, open_questions=len(questions), questions=questions,
                    visual_review=status["visual_review"], warnings=status["warnings"], inputs=before,
                    md_sha256=sha256_file(note),
                    figures={name: sha256_file(draft / "figures" / name)
                             for _, result in pages.values() for name in result.boxes})
    hwlib.write_json(draft / "manifest.json", manifest)
    hwlib.write_text(work / "checks/questions.md", project.questions_text(questions))
    return dict(draft=str(note), pages=len(pages), open_questions=len(questions),
                warnings=status["warnings"], visual_review=status["visual_review"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--title")
    parser.add_argument("--review-mode", choices=project.MODES)
    args = parser.parse_args()
    try:
        print(json.dumps(build(args.work.resolve(), args.title, args.review_mode), ensure_ascii=False))
    except (ValueError, OSError) as exc:
        hwlib.fail(str(exc))
