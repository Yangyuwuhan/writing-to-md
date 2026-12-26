#!/usr/bin/env python3
"""Validate and publish one staged delivery. The standalone CLI reads an explicit draft."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True

import assemble
from bundle import entry_text, figure_file, sha256_file, visible_markdown
import hwlib
import mdcheck
import project
import visual_review


def check_figures(note: Path, pages: dict, hashes: dict) -> None:
    """Every crop reference must be visible, even when several share a file."""
    expected = {f"figures/{name}": len(refs) for _, page in pages.values() for name, refs in page.crop_refs.items()}
    visible = visible_markdown(hwlib.read_text(note))
    actual = Counter(match[1].strip() for match in hwlib.IMAGE_RE.finditer(visible))
    if actual != expected:
        mismatched = sorted(link for link in actual.keys() | expected.keys() if actual[link] != expected.get(link))
        raise ValueError("正文图片引用与源稿不符，请检查代码围栏或排版模板：" + "、".join(mismatched))
    for name, digest in hashes.items():
        path = figure_file(note.parent, f"figures/{name}")
        if sha256_file(path) != digest:
            raise ValueError(f"交付包裁图复制校验失败：{name}")


def review_text(report: dict, manifest: dict, image_count: int, line_count: int) -> str:
    questions = project.questions_text(manifest["questions"]).split("\n", 1)[1].strip()
    lines = [
        "# 交付说明",
        "",
        f"- 生成时间：{datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"- 正文：`note.md`（{manifest['pages']} 页，{line_count} 行）",
        f"- 图片：`figures/`（{image_count} 个文件）" if image_count else "- 图片：无",
    ]
    if report["ok"]:
        lines.append("- 自动检查：通过")
    else:
        lines.append(f"- 自动检查：未通过（{len(report['errors'])} 个问题）")
        for error in report["errors"]:
            lines.append(f"  - `{error['code']}` {error['message']}")
    visual = manifest["visual_review"]

    def numbers(key):
        return "、".join(map(str, visual[key])) or "无"

    lines += [f"- 审核模式为 {visual['mode']}，待确认 {len(manifest['questions'])} 项。",
              f"- 应目视复核的页码为 {numbers('required')}。",
              f"- 已登记目视复核的页码为 {numbers('checked')}。",
              f"- 未登记目视复核的页码为 {numbers('unreviewed')}。"]
    if manifest.get("boundaries"):
        lines.append("- 分工边界（项目页）：" + "、".join(f"{a} → {b}" for a, b in manifest["boundaries"]))
    lines.append("- 自动检查覆盖结构与格式。公式、标签和笔迹的辨读仍需对照原稿。")
    if manifest.get("warnings"):
        lines += ["", "## 警告", ""]
        for warning in manifest["warnings"]:
            lines.append(f"- p{warning.get('page') or '全稿'} · {warning['message']}")
    lines += ["", "## 待确认", "", questions]
    return "\n".join(lines) + "\n"


def publish(staged: Path, final: Path, force: bool) -> None:
    if not final.exists():
        staged.rename(final)
        return
    if not force or not final.is_dir() or final.resolve() != final:
        raise ValueError("已有交付包。确认重建并备份后加 --force")
    backups = final.parent / "work/backups"
    if backups.resolve() != backups:
        raise ValueError("备份目录不可使用链接")
    backups.mkdir(parents=True, exist_ok=True)
    backup = backups / datetime.now().strftime("final-%Y%m%d-%H%M%S-%f")
    final.rename(backup)
    try:
        staged.rename(final)
    except BaseException:
        backup.rename(final)
        raise


def finish(work, title=None, requested=None, force=False, *, cached=None, allow_errors=False):
    work = work.resolve()
    hwlib.require_project(work)
    final = work / "final"
    if final.exists() and not force:
        raise ValueError("已有交付包。确认重建并备份后加 --force")
    with TemporaryDirectory(prefix=".build-", dir=work / "work") as temp:
        staged = Path(temp) / "bundle"
        (staged / "figures").mkdir(parents=True)
        manifest, pages = assemble.render(work, staged, title, requested, cached=cached)
        note = staged / "note.md"
        if sha256_file(note) != manifest["md_sha256"]:
            raise ValueError("草稿与规范页不一致，请重新运行 flow.py finish")
        report = mdcheck.check(note, len(pages))
        if not report["ok"] and not allow_errors:
            raise ValueError("mdcheck failed: " + " | ".join(
                f"[{e['code']}] {e['message']}" for e in report["errors"]))
        check_figures(note, pages, manifest["figures"])
        visual = manifest["visual_review"]
        manifest["warnings"].extend(report["warnings"])
        if visual["mode"] == "focused":
            extra = {w["page"] for w in report["warnings"] if w.get("page")}
            visual["required"] = sorted(set(visual["required"]) | extra)
            visual["pending"] = sorted(set(visual["required"]) - set(visual["checked"]))
        if visual["pending"]:
            comparison = visual_review.preview(work, visual["pending"], project.snapshot(work))
            raise ValueError(f"待目视复核页 {visual['pending']}，请核对 {comparison['preview']} 后使用 flow.py review --checked 登记")

        count = len(manifest["figures"])
        manifest.update(released=report["ok"], released_at=datetime.now().astimezone().isoformat(timespec="seconds"),
                        deliverable="markdown")
        hwlib.write_json(staged / "manifest.json", manifest)
        review = review_text(report, manifest, count, len(hwlib.read_text(note).splitlines()))
        hwlib.write_text(staged / "review.md", review)
        hwlib.write_text(staged / "README.md", entry_text(manifest, count))
        assemble.check_current(work, manifest)
        publish(staged, final, force)

    return dict(output=str(final), released=report["ok"], pages=len(pages), images=count,
                deliverable=str(final / "note.md"), entry=str(final / "README.md"), warnings=manifest["warnings"],
                open_questions=manifest["open_questions"], review_mode=visual["mode"], visual_review=visual,
                boundaries=manifest["boundaries"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work", required=True)
    ap.add_argument("--force", action="store_true", help="replace an existing final/ (old one is backed up)")
    ap.add_argument("--allow-errors", action="store_true", help="write a deliverable with released=false")
    args = ap.parse_args()
    work = hwlib.workdir(args.work, required=True)
    try:
        draft = work / hwlib.DIRS["draft"]
        if not (draft / "manifest.json").is_file():
            raise ValueError("缺少草稿，请先运行 assemble.py")
        cached = project.read(draft / "manifest.json")
        result = finish(work, cached["title"], cached["review_mode"], args.force,
                        cached=cached, allow_errors=args.allow_errors)
        print(json.dumps(result, ensure_ascii=False))
    except (KeyError, TypeError, ValueError, OSError, AttributeError) as exc:
        hwlib.fail(f"草稿校验失败 {exc}")


if __name__ == "__main__":
    main()
