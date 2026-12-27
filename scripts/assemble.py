#!/usr/bin/env python3
"""Render an anchored note directly to staging, or cache a draft on explicit request."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import re
from pathlib import Path
import shutil
import sys

sys.dont_write_bytecode = True

import hwlib
import project
from bundle import export_name, figure_file, sha256_file
import styles
from revisions import Journal, now


def source_digest(work: Path) -> str:
    """Identify the exact editable inputs, independent of project location and caches."""
    work = work.resolve()
    paths = {work / hwlib.PROJECT_MARKER, work / "work/rule/rule.json", work / "work/rule/RULE.md"}
    for row in project.page_index(work)["pages"]:
        number = row["page"]
        paths.add(Journal(work, number).path)
        paths.add(work / hwlib.DIRS["pages"] / f"page-{number:03d}.png")
        if row["previous_image"]:
            paths.add(work / row["previous_image"])
    digest = sha256()
    for path in sorted(paths, key=lambda p: p.as_posix()):
        if path.resolve() != path:
            raise ValueError(f"源文件不可使用链接 {path}")
        digest.update(path.relative_to(work).as_posix().encode("utf8") + b"\0")
        digest.update(sha256_file(path).encode("ascii"))
    return digest.hexdigest()


def default_title(work, index, pages):
    previous = work / "work/manifest.json"
    if previous.is_file():
        return project.read(previous)["output_name"]
    for doc, result in pages.values():
        for block in doc["blocks"]:
            if not isinstance(block, dict):
                continue
            for key, value in block.items():
                if result.modules.get(key, {}).get("type") == "heading" and isinstance(value, str):
                    plain = styles.render(value, None, "none").replace("**", "").replace("$", "")
                    if plain.strip():
                        return plain
    source = Path(index["source"])
    name = source.stem if source.suffix else source.name
    if name and not re.fullmatch(r"(?i)(?:img|dsc|scan|微信图片|扫描件)?[\d\s._-]+", name):
        return name
    return "手写笔记-" + index["created_at"][:10].replace("-", "")


def render(work: Path, folder: Path, title=None, requested=None, *, cached=None):
    """Generate the canonical manifest and text. A manual draft can reuse its crops."""
    pending = project.pending_inputs(work)
    if pending:
        raise ValueError(f"存在未提交页稿 {pending}，请先处理 work/incoming/")
    before = source_digest(work)
    index = project.page_index(work)
    status, pages, questions = project.inspect(work, requested)
    if not status["ready"]:
        raise ValueError("项目未通过检查 " + json.dumps(status["issues"], ensure_ascii=False))
    fragments, parts = [], []
    for page, (doc, result) in pages.items():
        if cached is None:
            result.materialize(work, folder / "figures")
        parts.append((f"<!-- page:{page} -->\n\n" + result.markdown.strip("\n")).rstrip("\n"))
        info = index["pages"][page - 1]
        fragments.append(dict(page=page, confidence=doc["confidence"], source=info["source"],
                              source_page=info.get("source_page"), source_index=info["source_index"],
                              continuation=result.continuation))
    text = "\n\n".join(parts) + "\n"
    md_sha256 = sha256(text.encode("utf8")).hexdigest()
    names = [name for _, result in pages.values() for name in result.boxes]
    if cached is None:
        hwlib.write_text(folder / "note.md", text)
        figures = {name: sha256_file(folder / "figures" / name) for name in names}
    else:
        if (cached["source_digest"] != before or cached["md_sha256"] != md_sha256
                or cached["pages"] != len(pages)):
            raise ValueError("源稿、原图或草稿已变，请重新运行 flow.py finish")
        draft = work / hwlib.DIRS["draft"]
        figures = cached["figures"]
        if not isinstance(figures, dict) or set(figures) != set(names):
            raise ValueError("裁图清单与源稿不符，请重新运行 flow.py finish")
        shutil.copy2(draft / "note.md", folder / "note.md")
        for name in names:
            source = figure_file(draft, "figures/" + name)
            shutil.copy2(source, folder / "figures" / name)
    name = export_name((title or "").strip() or default_title(work, index, pages))
    manifest = dict(title=name, generated_at=now(),
                    source_note="note.md", protocol=3, rule=status["rule"], review_mode=status["review_mode"],
                    pages=len(pages), fragments=fragments, open_questions=len(questions), questions=questions,
                    visual_review=status["visual_review"], warnings=status["warnings"],
                    boundaries=status["boundaries"], original_inputs=index.get("inputs", []), source_digest=before,
                    md_sha256=md_sha256, figures=figures)
    return manifest, pages


def check_current(work: Path, manifest: dict) -> None:
    if source_digest(work) != manifest["source_digest"] or project.pending_inputs(work):
        raise ValueError("源稿、规则或原图已变，请重新运行 flow.py finish")


def build(work, title=None, requested=None):
    """Optional two-step CLI. Normal finish keeps no draft or diagnostic report."""
    work = work.resolve()
    draft = work / hwlib.DIRS["draft"]
    if draft.resolve() != draft:
        raise ValueError("草稿目录不可使用链接")
    note = draft / "note.md"
    if note.exists():
        prior = hwlib.read_json(draft / "manifest.json")
        if not isinstance(prior, dict) or prior.get("md_sha256") != sha256_file(note):
            raise ValueError(f"草稿已被手动修改，请先将 {note} 移到其他位置保存")
    manifest, _ = render(work, draft, title, requested)
    check_current(work, manifest)
    hwlib.write_json(draft / "manifest.json", manifest)
    return dict(draft=str(note), pages=manifest["pages"], open_questions=manifest["open_questions"],
                warnings=manifest["warnings"], visual_review=manifest["visual_review"])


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
