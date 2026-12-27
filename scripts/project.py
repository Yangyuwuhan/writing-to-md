"""Frozen inputs, page inspection and audit scope for transcription projects."""
from __future__ import annotations

import json
import re
from pathlib import Path

import document
import hwlib
import rulebook
from bundle import sha256_file
from revisions import Journal

MODES = ("quick", "focused", "full")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def settings(work):
    marker = read(work / hwlib.PROJECT_MARKER)
    if not isinstance(marker, dict) or marker.get("protocol") != 3 or marker.get("review_mode") not in MODES:
        raise ValueError("需要由 flow.py start 建立的项目，协议版本应为 3，并包含有效的审核模式。")
    return marker


def review_mode(work, requested=None):
    mode = settings(work)["review_mode"]
    if requested and MODES.index(requested) < MODES.index(mode):
        raise ValueError(f"项目要求 {mode} 审核，交付时只可提高审核等级。")
    return requested or mode


def freeze(work, profile, artifacts, mode, started, debug=False):
    folder = work / "work/rule"
    hwlib.write_json(folder / "rule.json", profile)
    hwlib.write_text(folder / "RULE.md", artifacts["RULE.md"])
    (work / "work/incoming").mkdir()
    marker = work / hwlib.PROJECT_MARKER
    hwlib.write_json(marker, dict(read(marker), protocol=3, rule=profile["id"],
                                  review_mode=mode, started_at=started, debug=debug, boundaries=[]))


def snapshot(work):
    marker = settings(work)
    profile = read(work / "work/rule/rule.json")
    rulebook.validate_profile(profile)
    if profile["id"] != marker["rule"]:
        raise ValueError("项目与规则快照不匹配。")
    return profile


def page_index(work):
    data = settings(work)
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, list) or not pages:
        raise ValueError("页图索引为空或损坏")
    previous_index = 0
    for number, item in enumerate(pages, 1):
        if not isinstance(item, dict) or type(item.get("page")) is not int or item["page"] != number:
            raise ValueError(f"页图索引不连续，第 {number} 页缺失")
        position = item.setdefault("source_index", number)
        if type(position) is not int or position <= previous_index:
            raise ValueError(f"第 {number} 页原稿页序无效")
        expected = None
        if position > 1:
            expected = (f"work/pages/page-{number-1:03d}.png" if previous_index == position-1
                        else f"work/pages/context/source-{position-1:06d}.png")
        if item.setdefault("previous_image", expected) != expected:
            raise ValueError(f"第 {number} 页上一页路径与原稿页序不符")
        previous_index = position
    pairs = data.get("boundaries")
    if not isinstance(pairs, list):
        raise ValueError("缺少分工边界记录")
    for pair in pairs:
        if (not isinstance(pair, list) or len(pair) != 2 or any(type(n) is not int for n in pair)
                or not 1 <= pair[0] < pair[1] <= len(pages) or pair[1] != pair[0]+1
                or pages[pair[1]-1]["source_index"] != pages[pair[0]-1]["source_index"]+1):
            raise ValueError(f"分工边界不对应相邻的原稿页 {pair}")
    return data


def verify_png(path, size=None):
    from PIL import Image
    try:
        with Image.open(path) as opened:
            if opened.format != "PNG" or (size and opened.size != size):
                raise ValueError("页图格式或分辨率与索引不符")
            opened.verify()
    except (OSError, SyntaxError, ValueError) as exc:
        raise ValueError(f"无法读取页图 {path} · {exc}") from exc


def page_context(work, item, *, for_model=False):
    """Paths for one transcription task, including a read-only look behind it."""
    work = work.resolve()
    page = item["page"]
    current = work / hwlib.DIRS["pages"] / f"page-{page:03d}.png"
    inbox = work / "work/incoming"
    if for_model and inbox.resolve() != inbox:
        raise ValueError("待提交目录不可使用链接")
    previous = work / item["previous_image"] if item["previous_image"] else None
    images = [previous, current] if previous else [current]
    for image in images:
        if image.resolve() != image or not image.is_file():
            raise ValueError(f"缺少原稿或上下文页图，或使用了链接：{image}")
    # Context-only images have no transcript of their own to trigger inspection.
    if previous and (for_model or previous.parent.name == "context"):
        verify_png(previous)
    return dict(item, image=str(current), previous_image=str(previous) if previous else None,
                images=[str(p) for p in images], output_file=str(inbox / f"page-{page:03d}.json"))


def input_numbers(folder):
    numbers = []
    for path in folder.iterdir():
        match = re.fullmatch(r"page-(\d+)\.json", path.name, re.IGNORECASE)
        if match:
            number = int(match[1])
            if path.name != f"page-{number:03d}.json" or number < 1:
                raise ValueError(f"无效的提交文件名 {path.name}，请使用 page-NNN.json")
            numbers.append(number)
        elif re.fullmatch(r"\.page-\d+\.json-[a-f0-9]{32}", path.name):
            raise ValueError(f"发现中断的提交，请先核对临时文件 {path}")
    return sorted(numbers)


def pending_inputs(work):
    inbox = work.resolve() / "work/incoming"
    if inbox.resolve() != inbox:
        raise ValueError("待提交目录不可使用链接")
    return input_numbers(inbox) if inbox.exists() else []


def source_warnings(index):
    """Referenced sources can move. Transcription always uses the frozen PNGs."""
    if not index["reference"]:
        return []
    root = Path(index["source"])
    warnings = []
    for item in index["inputs"]:
        name = item["file"]
        path = root if root.is_file() else root / name
        try:
            if path.stat().st_size == item["size"] and sha256_file(path) == item["sha256"]:
                continue
        except OSError:
            pass
        warnings.append(f"原文件已移动、不可读或已改变，项目继续使用导入时的页图：{name}")
    return warnings


def check_continuation(item, result):
    if result.continuation and not item["previous_image"]:
        raise ValueError("原稿首页没有上一页，不能标为续写")


def questions_text(questions):
    lines = ["# 待确认", ""]
    for q in questions:
        text = " ".join(q["text"].replace(chr(96), "'").split())
        location = f" · 原图区域 {q['box']}" if q.get("box") else ""
        lines.append(f"- **p{q['page']}** · {chr(96)}{q['path']}{chr(96)} · {chr(96)}{text}{chr(96)}{location}")
    return "\n".join(lines if questions else lines + ["（无）"]) + "\n"


def page_warnings(index, page, result, doc):
    warnings = list(result.warnings)
    from mdcheck import math_warnings
    masked, _ = hwlib.scan_code(result.markdown.splitlines())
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
    folder = work / hwlib.DIRS["transcripts"]
    boundaries = index["boundaries"]
    edges = {number for pair in boundaries for number in pair}
    names = {f"page-{p:03d}.doc.json" for p in pages}
    for path in folder.glob("page-*"):
        if path.suffix in (".md", ".json") and path.name not in names:
            issues.append(dict(code="unexpected-fragment", path=str(path)))
    for page in pages:
        image = work / hwlib.DIRS["pages"] / f"page-{page:03d}.png"
        file = Journal(work, page).path
        if not image.is_file():
            issues.append(dict(code="missing-image", page=page, path=str(image)))
            continue
        if not file.is_file():
            issues.append(dict(code="missing-fragment", page=page, path=str(file)))
            continue
        try:
            original = index["pages"][page - 1]
            page_context(work, original)
            verify_png(image, (original.get("width"), original.get("height")))
            doc = document.read_page(file, page)
            result = document.Page(doc["blocks"], profile, page)
            check_continuation(original, result)
            hints = page_warnings(index, page, result, doc)
            if page in edges or result.boxes or result.questions or result.continuation or hints:
                focus.append(page)
            warnings.extend(dict(page=page, message=hint) for hint in hints)
            questions.extend(result.questions)
            fragments[page] = (doc, result)
        except (ValueError, OSError, SyntaxError) as exc:
            issues.append(dict(code="invalid-fragment", page=page, message=str(exc)))
    visual = visual_review.state(work, list(fragments), mode, focus, index)
    incoming = pending_inputs(work)
    if incoming:
        issues.append(dict(code="unsubmitted-input", pages=incoming))
    report = dict(project=str(work), expected=pages, format="json", rule=profile["id"],
                  boundaries=boundaries, incoming=incoming,
                  pending_boundaries=[pair for pair in boundaries if not set(pair).issubset(visual["checked"])],
                  continuations=[p for p, (_, r) in fragments.items() if r.continuation],
                  counts={p:r.counts for p, (_, r) in fragments.items()},
                  completed=list(fragments), pending=[p for p in pages if p not in fragments],
                  issues=issues, warnings=warnings, ready=not issues, review_mode=mode,
                  visual_review=visual, open_questions=len(questions))
    return report, fragments, questions
