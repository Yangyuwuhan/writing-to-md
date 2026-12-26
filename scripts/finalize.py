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
from collections import Counter
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hwlib
import project
import assemble
import visual_review
from bundle import entry_text, figure_file, sha256_file, visible_markdown  # noqa: E402


def collect_figures(note: Path, pages: dict, hashes: dict) -> list[Path]:
    """Every crop reference must be visible, even when several share a file."""
    expected = {name: len(refs) for _, page in pages.values() for name, refs in page.crop_refs.items()}
    if not isinstance(hashes, dict) or hashes.keys() != expected.keys():
        hwlib.fail("裁图清单与源稿不符，请重新运行 flow.py finish")
    visible = visible_markdown(hwlib.read_text(note))
    actual = Counter(match[1].strip() for match in hwlib.IMAGE_RE.finditer(visible))
    links = {f"figures/{name}": count for name, count in expected.items()}
    if actual != links:
        mismatched = sorted(link for link in actual.keys() | links.keys() if actual[link] != links.get(link))
        hwlib.fail("正文图片引用与源稿不符，请检查代码围栏或排版模板：" + "、".join(mismatched))
    figures = []
    for name, digest in hashes.items():
        path = figure_file(note.parent, f"figures/{name}")
        if sha256_file(path) != digest:
            hwlib.fail(f"裁图已变：{name}，请重新运行 flow.py finish")
        figures.append(path)
    return figures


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
    questions = project.questions_text(manifest["questions"]).split("\n", 1)[1].strip()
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
    visual = manifest.get("visual_review")
    if visual:
        def numbers(key):
            return "、".join(map(str, visual[key])) or "无"
        lines += [f"- 审核模式为 {visual['mode']}，待确认 {len(manifest['questions'])} 项。",
                  f"- 应目视复核的页码为 {numbers('required')}。",
                  f"- 已登记目视复核的页码为 {numbers('checked')}。",
                  f"- 未登记目视复核的页码为 {numbers('unreviewed')}。",
                  "- 自动检查覆盖结构与格式。公式、标签和笔迹的辨读仍需对照原稿。"]
    if manifest.get("warnings"):
        lines += ["", "## 警告", ""]
        for warning in manifest["warnings"]:
            lines.append(f"- p{warning.get('page') or '全稿'} · {warning['message']}")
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

    try:
        status, pages, questions = project.inspect(work, manifest["review_mode"])
        if (not status["ready"] or assemble.inputs(work, pages) != manifest["inputs"]
                or manifest["md_sha256"] != sha256_file(note)):
            hwlib.fail("源稿、原图或草稿已变，请重新运行 flow.py finish")
        figures = collect_figures(note, pages, manifest["figures"])
        visual = status["visual_review"]
        warnings = status["warnings"] + report["warnings"]
        if visual["mode"] == "focused":
            extra = {w["page"] for w in warnings if w.get("page")}
            visual["required"] = sorted(set(visual["required"]) | extra)
            visual["pending"] = sorted(set(visual["required"]) - set(visual["checked"]))
        if visual["pending"]:
            comparison = visual_review.preview(work, visual["pending"], project.snapshot(work))
            hwlib.fail(f"待目视复核页 {visual['pending']}，请核对 {comparison['preview']} 后使用 flow.py review --checked 登记")
        manifest.update(visual_review=visual, warnings=warnings, questions=questions,
                        open_questions=len(questions))
        hwlib.write_json(manifest_path, manifest)
    except (KeyError, ValueError, OSError) as exc:
        hwlib.fail(f"草稿校验失败 {exc}")
    pages_json = work / hwlib.DIRS["pages"] / "pages.json"
    page_data = hwlib.read_json(pages_json, {}) or {}
    original_inputs = page_data.get("inputs", []) if isinstance(page_data, dict) else []
    text = hwlib.read_text(note)
    line_count = len(text.splitlines())
    digest = manifest["md_sha256"]

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    tmp = work / f".final-tmp-{os.getpid()}"
    if tmp.exists():
        shutil.rmtree(tmp)
    try:
        tmp.mkdir(parents=True)
        shutil.copy2(note, tmp / "note.md")
        (tmp / "figures").mkdir()
        for source in figures:
            target = tmp / "figures" / source.name
            shutil.copy2(source, target)
            if not target.is_file() or sha256_file(target) != manifest["figures"][source.name]:
                hwlib.fail(f"交付包裁图复制校验失败：{source.name}")

        released = bool(report.get("ok"))
        final_manifest = {
            "title": manifest.get("title", "手写笔记"),
            "generated_at": manifest.get("generated_at"),
            "source_note": "note.md",
            "pages": manifest["pages"],
            "fragments": [
                {k: item.get(k) for k in ("page", "confidence", "source", "source_page", "source_index", "continuation")}
                for item in manifest.get("fragments", [])
            ],
            "protocol": 3, "rule": manifest["rule"], "review_mode": visual["mode"],
            "warnings": manifest["warnings"], "questions": questions, "open_questions": len(questions),
            "original_inputs": original_inputs,
            "released": released,
            "released_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "md_sha256": digest,
            "deliverable": "markdown",
        }
        if "visual_review" in manifest:
            final_manifest["visual_review"] = manifest["visual_review"]
        hwlib.write_json(tmp / "manifest.json", final_manifest)
        review = review_text(work, report, final_manifest, len(figures), line_count)
        hwlib.write_text(tmp / "review.md", review)
        hwlib.write_text(tmp / "README.md", entry_text(final_manifest, len(figures)))

        if sha256_file(tmp / "note.md") != digest:
            hwlib.fail("copied note.md hash does not match the draft")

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
