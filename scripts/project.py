"""Frozen inputs, page inspection and audit scope for V3 projects."""
from __future__ import annotations

import json
import re
from pathlib import Path

import document
import hwlib
import rulebook
from revisions import Journal

MODES = ("quick", "focused", "full")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def settings(work):
    marker = read(work / hwlib.PROJECT_MARKER)
    if not isinstance(marker, dict) or marker.get("protocol") != 3 or marker.get("review_mode") not in MODES:
        raise ValueError("需要 flow.py start 建立的 V3 项目。")
    return marker


def review_mode(work, requested=None):
    mode = settings(work)["review_mode"]
    if requested and MODES.index(requested) < MODES.index(mode):
        raise ValueError(f"项目要求 {mode} 审核，交付时只可提高审核等级。")
    return requested or mode


def freeze(work, profile, artifacts, mode, started):
    folder = work / "rule"
    hwlib.write_json(folder / "rule.json", profile)
    for filename in ("RULE.md", "GUIDE.md", "schema.json"):
        hwlib.write_text(folder / filename, artifacts[filename])
    (work / "incoming").mkdir()
    marker = work / hwlib.PROJECT_MARKER
    hwlib.write_json(marker, dict(read(marker), protocol=3, rule=profile["id"],
                                  review_mode=mode, started_at=started))


def snapshot(work):
    marker = settings(work)
    profile = read(work / "rule/rule.json")
    rulebook.validate_profile(profile)
    if profile["id"] != marker["rule"]:
        raise ValueError("项目与规则快照不匹配。")
    return profile


def page_index(work):
    settings(work)
    data = read(work / "pages/pages.json")
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, list) or not pages:
        raise ValueError("页图索引为空或损坏")
    for number, item in enumerate(pages, 1):
        if not isinstance(item, dict) or type(item.get("page")) is not int or item["page"] != number:
            raise ValueError(f"页图索引不连续，第 {number} 页缺失")
    return data


def questions_text(questions):
    lines = ["# 待确认", ""]
    for q in questions:
        text = " ".join(q["text"].replace(chr(96), "'").split())
        lines.append(f"- **p{q['page']}** · {chr(96)}{q['path']}{chr(96)} · {chr(96)}{text}{chr(96)}")
    return "\n".join(lines if questions else lines + ["（无）"]) + "\n"


def page_warnings(index, page, result, doc):
    warnings = list(result.warnings)
    from mdcheck import math_warnings, scan_code
    masked, _ = scan_code(result.markdown.splitlines())
    if any(re.match(r"^\s*\d+\.\s", line) for line in masked):
        warnings.append("段首数字和点可能被当作编号列表。")
    warnings.extend(math_warnings("\n".join(masked)))
    warnings.extend(w["message"] for w in index.get("warnings", []) if page in w.get("pages", []))
    if doc["confidence"] is not None and doc["confidence"] < 0.8:
        warnings.append("本页提交时标注的置信度低于 0.8。")
    return list(dict.fromkeys(warnings))


def inspect(work: Path, requested=None):
    """Read a project once per operation. No rendering of review artifacts here."""
    import visual_review
    index = page_index(work)
    mode = review_mode(work, requested)
    profile = snapshot(work)
    pages = list(range(1, len(index["pages"]) + 1))
    fragments, issues, warnings, questions, focus = {}, [], [], [], []
    folder = work / "transcripts"
    names = {f"page-{p:03d}.doc.json" for p in pages}
    for path in folder.glob("page-*"):
        if path.suffix in (".md", ".json") and path.name not in names:
            issues.append(dict(code="unexpected-fragment", path=str(path)))
    for page in pages:
        image = work / "pages" / f"page-{page:03d}.png"
        file = Journal(work, page).path
        if not image.is_file():
            issues.append(dict(code="missing-image", page=page, path=str(image)))
            continue
        if not file.is_file():
            issues.append(dict(code="missing-fragment", page=page, path=str(file)))
            continue
        try:
            from PIL import Image
            original = index["pages"][page - 1]
            with Image.open(image) as opened:
                if opened.format != "PNG" or opened.size != (original.get("width"), original.get("height")):
                    raise ValueError("页图格式或分辨率与索引不符")
                opened.verify()
            doc = document.read_page(file, page)
            result = document.Page(doc["blocks"], profile, page)
            hints = page_warnings(index, page, result, doc)
            if result.boxes or result.questions or hints:
                focus.append(page)
            warnings.extend(dict(page=page, message=hint) for hint in hints)
            questions.extend(result.questions)
            fragments[page] = (doc, result)
        except (ValueError, OSError, SyntaxError) as exc:
            issues.append(dict(code="invalid-fragment", page=page, message=str(exc)))
    visual = visual_review.state(work, list(fragments), mode, focus)
    report = dict(project=str(work), expected=pages, format="json", rule=profile["id"],
                  counts={p:r.counts for p, (_, r) in fragments.items()},
                  completed=list(fragments), pending=[p for p in pages if p not in fragments],
                  issues=issues, warnings=warnings, ready=not issues, review_mode=mode,
                  visual_review=visual, open_questions=len(questions))
    return report, fragments, questions
