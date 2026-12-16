"""Transcript assembly and page validation"""
from __future__ import annotations

import json

from smoke_support import check, fixture, ingest, run, write_fragment


def check_missing_page() -> None:
    with fixture() as (root, scans):
        missing = ingest(root, scans, "缺页")
        write_fragment(missing, 1, "## 只有第一页")
        result = run("assemble.py", "--work", str(missing), expect=2)
        check("missing pages" in result.stderr, "missing-page error not reported")
        check(not (missing / "draft" / "note.md").exists(), "missing page left a partial draft")


def check_marker_position() -> None:
    with fixture() as (root, scans):
        marker = ingest(root, scans, "锚点位置")
        (marker / "transcripts" / "page-001.md").write_text(
            "## 标题在锚点前\n\n<!-- page:1 -->\n\n正文。\n", encoding="utf-8"
        )
        (marker / "transcripts" / "page-001.json").write_text('{"page": 1, "confidence": 0.9}\n', encoding="utf-8")
        write_fragment(marker, 2, "## 第二页")
        result = run("assemble.py", "--work", str(marker), expect=2)
        check("first line" in result.stderr, "marker-position error not reported")


def check_questions_and_backup() -> None:
    with fixture() as (root, scans):
        project = ingest(root, scans, "review")
        write_fragment(
            project,
            1,
            "**?unclear word**\n\n<!-- 原读法: earlier wording -->\n\n`**?literal example**`",
            confidence=0.79,
        )
        write_fragment(project, 2, "<!-- 存疑: second page -->", confidence=0.8)
        run("assemble.py", "--work", project, "--title", "Review")
        review = (project / "checks" / "questions.md").read_text(encoding="utf-8")
        for question in (
            "**p1** unclear：`unclear word`",
            "**p1** edit：`earlier wording`",
            "**p1** low-confidence：`confidence=0.79`",
            "**p2** doubt：`second page`",
        ):
            check(question in review, f"missing review entry: {question}")
        check("literal example" not in review, "inline code was collected as a review question")
        draft = project / "draft"
        original_note = (draft / "note.md").read_bytes()
        original_manifest = (draft / "manifest.json").read_bytes()
        check(json.loads(original_manifest)["open_questions"] == 4, "unexpected review question count")

        write_fragment(project, 1, "Revised text")
        result = run("assemble.py", "--work", project, expect=2)
        check("already exists" in result.stderr, "assemble did not diagnose the existing draft")
        check((draft / "note.md").read_bytes() == original_note, "failed assemble replaced the draft")
        run("assemble.py", "--work", project, "--force")
        backup, = (draft / "backups").iterdir()
        check((backup / "note.md").read_bytes() == original_note, "backup lost the previous draft")
        check((backup / "manifest.json").read_bytes() == original_manifest, "backup lost the previous manifest")
        check("Revised text" in (draft / "note.md").read_text(encoding="utf-8"), "draft was not rebuilt")
        manifest = json.loads((draft / "manifest.json").read_text(encoding="utf-8"))
        check(manifest["title"] == "Review", "rebuilding lost the existing title")


def main() -> None:
    check_missing_page()
    check_marker_position()
    check_questions_and_backup()
    print("ok: Transcript assembly and page validation")


if __name__ == "__main__":
    main()
