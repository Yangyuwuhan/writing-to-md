#!/usr/bin/env python3
"""Release a Markdown deliverable after running the checks.

Usage:
    python finalize.py --work <project> [--force] [--allow-errors]

The default is a strict release: mdcheck must pass, the manifest and page count
must agree, every referenced figure must exist, and the copied note is verified.
--allow-errors writes a deliverable with released=false for inspection or salvage.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hwlib  # noqa: E402
from bundle import entry_text, sha256_file  # noqa: E402


def collect_figures(note: Path) -> list[Path]:
    """Return referenced figure files, validated against draft/figures."""
    text = hwlib.read_text(note)
    targets = hwlib.iter_image_links(text)
    figures_root = (note.parent / "figures").resolve()
    files: list[Path] = []
    for target in targets:
        if not target.startswith("figures/") or ".." in Path(target).parts:
            hwlib.fail(f"invalid figure link: {target}")
        path = (note.parent / target).resolve()
        if not hwlib.is_within(path, figures_root):
            hwlib.fail(f"figure escapes draft/figures: {target}")
        if not path.is_file():
            hwlib.fail(f"figure not found: {target}")
        files.append(path)
    return list(dict.fromkeys(files))


def run_mdcheck(work: Path, *, quiet: bool = False) -> dict:
    script = Path(__file__).with_name("mdcheck.py")
    result = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(script), "--work", str(work)],
        capture_output=True,
        encoding="utf-8",
    )
    if not quiet and result.stdout.strip():
        print(result.stdout.rstrip())
    if result.stderr.strip():
        print(result.stderr.rstrip(), file=sys.stderr)
    report_path = work / hwlib.DIRS["checks"] / "mdcheck.json"
    report = hwlib.read_json(report_path, None)
    if not isinstance(report, dict):
        hwlib.fail("mdcheck did not write a report")
    if result.returncode not in (0, 1):
        hwlib.fail(f"mdcheck failed with exit code {result.returncode}")
    return report


def review_text(
    work: Path,
    report: dict,
    manifest: dict,
    image_count: int,
    line_count: int,
) -> str:
    questions_path = work / hwlib.DIRS["checks"] / "questions.md"
    if questions_path.exists():
        body = hwlib.read_text(questions_path).strip()
        body = body.replace("# 待确认", "", 1).strip()
        questions = body if body else "（无）"
    else:
        questions = "（无）"

    lines = [
        "# 交付说明",
        "",
        f"- 生成时间：{datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"- 正文：`note.md`（{manifest.get('pages', report.get('pages', '?'))} 页，{line_count} 行）",
        f"- 图片：`figures/`（{image_count} 个文件）" if image_count else "- 图片：无",
    ]
    if report.get("ok"):
        lines.append("- 自动检查：通过")
    else:
        errors = report.get("errors", [])
        lines.append(f"- 自动检查：未通过（{len(errors)} 个问题）")
        for error in errors:
            lines.append(f"  - `{error.get('code')}` {error.get('message')}")
    if report.get("warnings"):
        lines += ["", "## 警告", ""]
        for warning in report["warnings"]:
            lines.append(f"- `{warning.get('code')}` {warning.get('message')}")
    hints = hwlib.read_json(work / hwlib.DIRS["checks"] / "style.json", {}).get("warnings", [])
    if hints:
        lines += ["", "## 样式兼容提示", "", *[f"- {hint}" for hint in hints]]
    lines += ["", "## 待确认", "", questions]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--force", action="store_true", help="replace an existing final/ (old one is backed up)")
    ap.add_argument("--allow-errors", action="store_true", help="write a deliverable with released=false")
    args = ap.parse_args()

    work = hwlib.workdir(args.work, required=True)
    hwlib.require_project(work)
    draft = work / hwlib.DIRS["draft"]
    note = draft / "note.md"
    manifest_path = draft / "manifest.json"
    if not note.is_file():
        hwlib.fail(f"missing {note}; run assemble.py first")
    if not manifest_path.is_file():
        hwlib.fail(f"missing {manifest_path}; run assemble.py first")
    manifest = hwlib.read_json(manifest_path, {})
    if not isinstance(manifest, dict):
        hwlib.fail(f"invalid {manifest_path}")
    if not isinstance(manifest.get("pages"), int) or manifest["pages"] < 1:
        hwlib.fail(f"{manifest_path}: pages must be a positive integer")
    if not (work / hwlib.DIRS["pages"] / "pages.json").is_file():
        hwlib.fail(f"missing {work / hwlib.DIRS['pages'] / 'pages.json'}; run ingest.py first")

    final = work / hwlib.DIRS["final"]
    if final.exists() and not args.force:
        hwlib.fail(f"{final} already exists; use --force to replace it (a backup is kept)")

    report = run_mdcheck(work)
    if not report.get("ok") and not args.allow_errors:
        hwlib.fail("mdcheck failed; fix the note or pass --allow-errors to write an unreleased deliverable")
    if report.get("ok") is False and args.allow_errors:
        print("warning: writing an unreleased deliverable because --allow-errors was used", file=sys.stderr)

    note_pages = report.get("pages")
    if note_pages != manifest["pages"]:
        hwlib.fail(f"manifest says {manifest['pages']} pages, note has {note_pages}")
    if report.get("expected_pages") is not None and report["expected_pages"] != manifest["pages"]:
        hwlib.fail(
            f"pages.json says {report['expected_pages']} pages, manifest says {manifest['pages']}"
        )

    figures = collect_figures(note)
    pages_json = work / hwlib.DIRS["pages"] / "pages.json"
    page_data = hwlib.read_json(pages_json, {}) or {}
    original_inputs = page_data.get("inputs", []) if isinstance(page_data, dict) else []
    text = hwlib.read_text(note)
    line_count = len(text.splitlines())
    digest = sha256_file(note)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    tmp = work / f".final-tmp-{os.getpid()}"
    if tmp.exists():
        shutil.rmtree(tmp)
    try:
        tmp.mkdir(parents=True)
        shutil.copy2(note, tmp / "note.md")
        (tmp / "figures").mkdir()
        for source in figures:
            relative = source.relative_to((note.parent / "figures").resolve())
            target = tmp / "figures" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)

        released = bool(report.get("ok"))
        final_manifest = {
            "title": manifest.get("title", "手写笔记"),
            "generated_at": manifest.get("generated_at"),
            "source_note": "note.md",
            "pages": manifest["pages"],
            "fragments": [
                {"page": item.get("page"), "confidence": item.get("confidence")}
                for item in manifest.get("fragments", [])
            ],
            "open_questions": manifest.get("open_questions", 0),
            "original_inputs": original_inputs,
            "released": released,
            "released_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "md_sha256": digest,
            "deliverable": "markdown",
        }
        hwlib.write_json(tmp / "manifest.json", final_manifest)
        review = review_text(work, report, final_manifest, len(figures), line_count)
        hwlib.write_text(tmp / "review.md", review)
        hwlib.write_text(tmp / "README.md", entry_text(final_manifest, len(figures)))

        if sha256_file(tmp / "note.md") != digest:
            hwlib.fail("copied note.md hash does not match the draft")
        copied_targets = hwlib.iter_image_links(hwlib.read_text(tmp / "note.md"))
        for target in copied_targets:
            if not (tmp / target).is_file():
                hwlib.fail(f"copied deliverable is missing figure: {target}")

        if final.exists():
            backup = work / f"final.backup-{stamp}"
            index = 0
            while backup.exists():
                index += 1
                backup = work / f"final.backup-{stamp}-{index}"
            shutil.move(str(final), str(backup))
        tmp.replace(final)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise

    print(
        json.dumps(
            {
                "output": str(final),
                "released": released,
                "pages": manifest["pages"],
                "images": len(figures),
                "deliverable": str(final / "note.md"),
                "entry": str(final / "README.md"),
            },
            ensure_ascii=False,
        )
    )
    print(f"output: {final}")


if __name__ == "__main__":
    main()
