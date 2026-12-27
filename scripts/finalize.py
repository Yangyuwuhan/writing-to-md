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
from urllib.parse import quote

sys.dont_write_bytecode = True

import assemble
from bundle import (export_name, figure_file, inline_text, numbered_name, release_paths, sha256_file,
                    verify_export, visible_markdown)
from revisions import Journal, source_array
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


def review_text(report: dict, manifest: dict, image_count: int, line_count: int, *, note_link=None) -> str:
    questions = project.questions_text(manifest["questions"]).split("\n", 1)[1].strip()
    if note_link is None:
        note_link = quote(f"../{manifest['output_name']}/{manifest['source_note']}")
    sources = dict.fromkeys(f["file"] for f in manifest.get("original_inputs", []) if "file" in f)
    lines = [
        "# " + inline_text(manifest["title"]),
        "",
        f"[打开正文]({note_link})",
        "",
        "## 转录概况",
        "",
        "- 原稿来源为 " + ("、".join(inline_text(s) for s in sources) or "未记录"),
        f"- 生成时间：{datetime.now().astimezone().isoformat(timespec='seconds')}",
        f"- 正文共 {manifest['pages']} 页，{line_count} 行。插图 {image_count} 张。",
        f"- 已保留 {len(manifest['json_files'])} 份逐页 JSON。" if manifest.get("json_files") else "- 未导出页稿 JSON。",
    ]
    if manifest.get("rule"):
        lines.append(f"- 本次使用 `{manifest['rule']}` 规则。")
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


def export_options(parser):
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--force", action="store_true", help="back up and replace the previous export")
    action.add_argument("--new-copy", action="store_true", help="keep the old folder and export to a free name")
    parser.add_argument("--overwrite-edits", action="store_true", help="with --force, back up external edits before replacing")
    parser.add_argument("--keep-json", action="store_true", help="also export the accepted page arrays to json/")


def export_folder(work, title, replace):
    """Reserve work/ and never overwrite an unrelated note, even with --force."""
    candidate = work / title
    number = 2
    while candidate != replace and (candidate.exists() or candidate.is_symlink()):
        candidate = work / numbered_name(title, number)
        number += 1
    return candidate


def write_arrays(work, pages, folder):
    folder.mkdir()
    hashes = {}
    for page, (doc, _) in pages.items():
        path = folder / f"page-{page:03d}.json"
        path.write_bytes(source_array(Journal(work, page).path.read_bytes(), doc))
        hashes[path.name] = sha256_file(path)
    return hashes


def publish(work, staged, final, previous, *, new_copy, overwrite_edits):
    """Commit the portable folder, review and manifest together, rolling back failed renames."""
    state = work / "work"
    old = release_paths(work, previous)[0] if previous else None
    if previous and not new_copy:
        if old.is_symlink() or (old.exists() and not old.is_dir()):
            raise ValueError("上次交付路径不再是普通目录")
        if not overwrite_edits:
            try:
                verify_export(work, previous)
            except (ValueError, OSError) as exc:
                raise ValueError(f"上次交付有外部修改或文件缺失。可用 --new-copy 另存，"
                                 f"或确认后用 --force --overwrite-edits 备份并覆盖。{exc}") from exc
    backup = None
    moves = []
    if previous:
        backups = state / "backups"
        if backups.resolve() != backups:
            raise ValueError("备份目录不可使用链接")
        backup = backups / datetime.now().strftime("final-%Y%m%d-%H%M%S-%f")
        if not new_copy and old.exists():
            moves.append((old, backup / old.name))
        report = state / "review.md"
        if report.is_file() and new_copy:
            # Only the report moves on "save a copy". Its target stays put.
            adjusted = staged.parent / "prior-review.md"
            link = "[打开正文](".encode()
            old_link = quote(f"../{old.name}/{previous['source_note']}").encode()
            adjusted.write_bytes(report.read_bytes().replace(link + old_link, link + b"../../../" + old_link, 1))
            moves.extend([(report, staged.parent / "original.md"), (adjusted, backup / "work/review.md")])
        elif report.is_file():
            moves.append((report, backup / "work/review.md"))
        moves.append((state / "manifest.json", backup / "work/manifest.json"))
        (backup / "work").mkdir(parents=True)
    moves.append((staged, final))
    moves.extend((staged.parent / name, state / name) for name in ("review.md", "manifest.json"))
    done = []
    try:
        for source, target in moves:
            if target.exists() or target.is_symlink():
                raise ValueError(f"目标路径已被占用 {target}")
            source.rename(target)
            done.append((source, target))
    except BaseException:
        for source, target in reversed(done):
            target.rename(source)
        if backup:
            (backup / "work").rmdir()
            backup.rmdir()
        raise
    return str(backup) if backup else None


def finish(work, title=None, requested=None, force=False, *, cached=None, allow_errors=False,
           keep_json=False, new_copy=False, overwrite_edits=False):
    work = work.resolve()
    hwlib.require_project(work)
    state = work / "work"
    metadata = state / "manifest.json"
    review_file = state / "review.md"
    if any(p.resolve() != p or p.is_symlink() for p in (state, metadata, review_file)):
        raise ValueError("项目管理文件不可使用链接")
    if overwrite_edits and not force:
        raise ValueError("--overwrite-edits 需要同时指定 --force")
    if force and new_copy:
        raise ValueError("--force 和 --new-copy 只能选择一个")
    previous = project.read(metadata) if metadata.exists() else None
    old = None
    if previous is not None:
        old, _ = release_paths(work, previous)
        if not force and not new_copy:
            raise ValueError("已有交付包。用 --new-copy 另存或确认后用 --force 重建并备份")
    elif review_file.exists() or metadata.exists():
        raise ValueError("现有管理文件不完整，请先检查 work/manifest.json 和 work/review.md")
    with TemporaryDirectory(prefix=".build-", dir=state) as temp:
        staged = Path(temp) / "bundle"
        (staged / "figures").mkdir(parents=True)
        manifest, pages = assemble.render(work, staged, title, requested, cached=cached)
        base = manifest["title"]
        if previous and not title:
            base = export_name(previous.get("base_name", base))
        final = export_folder(work, base if new_copy else manifest["title"], old if force else None)
        name = final.name
        manifest.update(title=name, base_name=base, output_name=name, source_note=name+".md")
        note = staged / manifest["source_note"]
        if note.name != "note.md":
            (staged / "note.md").rename(note)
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
        manifest["json_files"] = write_arrays(work, pages, staged / "json") if keep_json else {}
        review = review_text(report, manifest, count, len(hwlib.read_text(note).splitlines()))
        hwlib.write_text(Path(temp) / "review.md", review)
        hwlib.write_json(Path(temp) / "manifest.json", manifest)
        assemble.check_current(work, manifest)
        if (project.read(metadata) if metadata.exists() else None) != previous:
            raise ValueError("构建期间已有其他交付，请重新核对")
        backup = publish(work, staged, final, previous, new_copy=new_copy, overwrite_edits=overwrite_edits)

    return dict(output=str(final), released=report["ok"], pages=len(pages), images=count,
                deliverable=str(final / note.name), entry=str(review_file), review=str(review_file),
                manifest=str(metadata), json_dir=str(final / "json") if keep_json else None,
                workspace_command=[sys.executable, str(hwlib.SKILL_DIR / "scripts/studio.py"), "--work", str(work)],
                backup=backup, warnings=manifest["warnings"],
                open_questions=manifest["open_questions"], review_mode=visual["mode"], visual_review=visual,
                boundaries=manifest["boundaries"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work", required=True)
    export_options(ap)
    ap.add_argument("--allow-errors", action="store_true", help="write a deliverable with released=false")
    args = ap.parse_args()
    work = hwlib.workdir(args.work, required=True)
    try:
        draft = work / hwlib.DIRS["draft"]
        if not (draft / "manifest.json").is_file():
            raise ValueError("缺少草稿，请先运行 assemble.py")
        cached = project.read(draft / "manifest.json")
        result = finish(work, cached["title"], cached["review_mode"], args.force,
                        cached=cached, allow_errors=args.allow_errors, keep_json=args.keep_json,
                        new_copy=args.new_copy, overwrite_edits=args.overwrite_edits)
        print(json.dumps(result, ensure_ascii=False))
    except (KeyError, TypeError, ValueError, OSError, AttributeError) as exc:
        hwlib.fail(f"草稿校验失败 {exc}")


if __name__ == "__main__":
    main()
