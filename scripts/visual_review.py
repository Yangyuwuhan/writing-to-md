"""Offline side-by-side proofreading, with explicit review of a specific draft."""
from __future__ import annotations

from difflib import unified_diff
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re

import document
import hwlib
from project import page_index, page_warnings, page_context
import review_markdown
from revisions import Journal, encoded, now


def file_hash(path):
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def signature(work, journal, index):
    names = [journal.folder / name for name in journal.names]
    names += [work / "rule/rule.json", work / "pages" / (journal.stem + ".png")]
    item = index["pages"][journal.page-1]
    if item["previous_image"]:
        names.append(work / item["previous_image"])
    return dict(revision=max(journal.versions(), default=0),
                source_index=item["source_index"],
                files={p.name: file_hash(p) if p.exists() else None for p in names})


def load_record(path):
    try:
        data = json.loads(path.read_bytes())
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def state(work, pages, mode, focus, index):
    checked, pending = [], []
    for page in pages:
        journal = Journal(work, page)
        record = load_record(journal.root / "checked.json")
        if record.get("signature") and record["signature"] == signature(work, journal, index):
            checked.append(page)
        else:
            pending.append(page)
    required = pages if mode == "full" else focus if mode == "focused" else []
    return dict(mode=mode, checked=checked, unreviewed=pending, required=required,
                pending=[p for p in required if p not in checked])


def confirm(work, pages):
    records = []
    index = page_index(work)
    for page in pages:
        journal = Journal(work, page)
        observed = load_record(work / "checks" / "visual" / (journal.stem + ".json"))
        if observed.get("signature") != signature(work, journal, index):
            raise ValueError(f"p{page} 未生成对照，或源稿、样式、原图已变。请重新 review 并看图复核")
        records.append((journal.root / "checked.json", dict(observed, checked_at=now())))
    for path, record in records:
        hwlib.write_json(path, record)
    return dict(checked=pages)


def reminders(text, counts):
    hints = []
    if "$" in text:
        hints.append("逐式读回分子、上下标、正负号和等号两侧，保留原稿错误。")
    if re.search(r"\\infty|∞|\\(?:le|ge|in)\b|[<>≤≥]|端点|区间", re.sub(r"<[^<>]*?>", "", text)):
        hints.append("对照端点、开闭区间及 0、±∞，不要按推导补写。")
    if set(counts) & {"question", "solution", "proof", "theorem", "proposition", "definition", "summary"}:
        hints.append("核对题号、证、解、注和小结，原稿无标签时检查默认标签是否多出。")
    elif counts.get("date"):
        hints.append("核对日期、时间和原有标签，留意划掉后改写的数字。")
    if counts.get("table"):
        hints.append("核对表头与空格、公式所在行列、合并范围和箭头。")
    if not text.strip():
        hints.append("当前为空白页，放大四角和浅色笔迹确认。")
    return hints


def changes(journal, stamp, current):
    latest = stamp["revision"]
    if not latest:
        return ""
    name = journal.path.name
    try:
        _, info = journal.read(latest)
        saved = info["files"].get(name) == stamp["files"][name]
        prior = latest - 1 if saved else latest
        if not prior:
            return ""
        files, _ = journal.read(prior)
        if name not in files:
            return ""
        old = files[name].decode("utf-8-sig")
        old = encoded(json.loads(old)["blocks"]).decode("utf-8")
    except (OSError, ValueError, TypeError, KeyError):
        return "<aside>旧稿无法对照，请用 history 检查归档。</aside>"
    diff = list(unified_diff(old.splitlines(), current.splitlines(), n=0, lineterm=""))
    if not diff:
        return ""
    lines = []
    for line in diff[2:]:
        tag = "ins" if line.startswith("+") else "del" if line.startswith("-") else "small"
        lines.append(f"<{tag}>{escape(line)}</{tag}>")
    return (f"<details><summary>对比第 {prior} 版与当前源稿</summary><pre>"
            + "\n".join(lines) + "</pre></details>")


def version(stamp):
    return sha256(encoded(stamp)).hexdigest()


def question_block(doc, question):
    """Resolve a path produced by Page, never a path supplied by the browser."""
    block = doc
    for key, index in re.findall(r"([a-z][a-z0-9_-]*)\[(\d+)\]", question["path"]):
        block = block[key][int(index)]
    key = "annotation" if "annotation" in block else document.module_key(block, question["path"])
    return block, key


def question_card(doc, q, number, image, item, live):
    block, key = question_block(doc, q)
    value = block[key]
    details = [f'<div class="question" data-index="{number}"><b>疑点 {number+1}</b> · '
               f'<small>{escape(q["path"])}</small><p>{escape(q["text"])}</p>']
    if q.get("box"):
        l, t, r, b = q["box"]
        # Show a magnified region with a little neighboring text, using the
        # original local PNG. No additional raster, crop file or image engine.
        x, y = max(0, l-30), max(0, t-20)
        w, h = min(1000, r+30)-x, min(1000, b+20)-y
        details.append(f'<a class="zoom" href="{image}" target="_blank" rel="noopener" '
                       f'style="aspect-ratio:{w*item["width"]}/{h*item["height"]}">'
                       f'<img alt="疑点 {number+1} 局部" src="{image}" style="width:{100000/w}%;'
                       f'left:{-100*x/w}%;top:{-100*y/h}%"></a>')
    if live:
        if isinstance(value, str):
            details.append(f'<label>该块原文<textarea rows="3">{escape(value)}</textarea></label>')
        details.append('<div class="actions">')
        if isinstance(value, str):
            details.append('<button data-action="correct">保存改字并解决</button>')
            details.append('<button class="secondary" data-action="undo" hidden>撤销改字</button>')
        if value:
            details.append('<button class="secondary" data-action="keep">保留原文并解决</button>')
        details.append('</div>')
    return "".join(details) + "</div>"


def panel(sections, pages, live):
    title = "逐页校对"
    css = (hwlib.ASSETS / "review.css").read_text(encoding="utf8")
    nav = "".join(f'<a href="#p{p}">第 {p} 页</a>' for p in pages)
    if live:
        control = '<button data-action="open">用默认阅读器打开</button>'
        script = '<script defer src="review.js"></script>'
        hint = '解决疑点会保存新版本。核对改动后，请单独登记本页。'
    else:
        control = '<a class="button" href="../draft/review-pages.md">查看选页 Markdown</a>'
        script = ""
        hint = '只读快照。运行 flow.py review --work 项目目录 --open 可改字并调用系统阅读器。'
    policy = "default-src 'none'; style-src 'unsafe-inline'; img-src 'self' "
    policy += "; script-src 'self'; connect-src 'self'" if live else "file:"
    return (f'<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>{title}</title>'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="Content-Security-Policy" content="{policy}">'
            f'<style>{css}</style>{script}<body><header><div><small>writing-to-md　/　共 {len(pages)} 页</small>'
            f'<h1>{title}</h1></div>{control}</header><div class="muted">{hint}</div>'
            '<div class="muted">简易预览保留公式和流程图源码。外部阅读器中的修改不会写回项目。</div>'
            f'<nav><div class="pages">{nav}</div><div role="status" id="message"></div></nav>'
            + "\n".join(sections) + "</body></html>\n")


def preview(work: Path, pages, style, *, live=False):
    from crop_review import sheets
    index = page_index(work)
    sections, reports, records, markdown = [], [], [], []
    checks = work / "checks"
    for page in pages:
        item = index["pages"][page-1]
        page_context(work, item)
        journal = Journal(work, page)
        stamp = signature(work, journal, index)
        doc = document.read_page(journal.path, page)
        result = document.Page(doc["blocks"], style, page)
        text = result.markdown
        markdown.append(f"<!-- page:{page} -->\n\n{text}")
        raw = encoded(doc["blocks"]).decode("utf-8")
        result.materialize(work)
        crops = sheets(work, page, result.boxes)
        questions = result.questions
        warnings = page_warnings(index, page, result, doc)
        hints = reminders(text, result.counts) + warnings
        image = f"../pages/{journal.stem}.png"
        previous = item["previous_image"]
        before = ""
        if previous:
            opened = " open" if result.continuation else ""
            before = (f'<details{opened}><summary>上一页 · 原稿第 {item["source_index"]-1} 页（仅供衔接）</summary>'
                      f'<a href="../{previous}" target="_blank" rel="noopener"><img loading="lazy" '
                      f'src="../{previous}" alt="上一页原图"></a></details>')
        marks, cards = [], []
        for i, q in enumerate(questions):
            if q.get("box"):
                l, t, r, b = q["box"]
                marks.append(f'<span class="mark" style="left:{l/10}%;top:{t/10}%;width:{(r-l)/10}%;height:{(b-t)/10}%"></span>')
            cards.append(question_card(doc, q, i, image, item, live))
        links = (before + f'<h3>当前页原图</h3><a class="sheet" href="{image}" target="_blank" rel="noopener">'
                 f'<img loading="lazy" src="{image}" alt="原稿第 {item["source_index"]} 页">{"".join(marks)}</a>')
        alerts = "".join(f"<li>{escape(h)}</li>" for h in hints)
        note = f"<aside><ul>{alerts}</ul></aside>" if alerts else ""
        source = f"<details><summary>查看 JSON 源稿</summary><pre>{escape(raw)}</pre></details>"
        diff = changes(journal, stamp, raw)
        figure = ""
        for crop in crops:
            src = crop.relative_to(checks).as_posix()
            figure += ('<figure><h3>裁图对照 · 核对边缘、标签和邻行文字</h3>'
                       f'<a href="{src}" target="_blank" rel="noopener"><img loading="lazy" src="{src}" alt="裁图对照"></a></figure>')
        checked = load_record(journal.root / "checked.json").get("signature") == stamp
        action = '<b>本页已核对</b>' if checked else ('<button data-action="confirm">确认本页已核对</button>' if live else "")
        label = " · 续写" if result.continuation else ""
        info = f'原稿第 {item["source_index"]} 页 · {escape(item["source"])} · 文件内第 {item.get("source_page", page)} 页'
        sections.append(
            f'<section id="p{page}" data-page="{page}" data-version="{version(stamp)}">'
            f'<div class="bar"><h2>第 {page} 页{label} · 待确认 {len(questions)} 项</h2>{action}</div>'
            f'<div class="meta">{info} · 版本 {stamp["revision"]}</div><div class="pair"><div>{links}</div>'
            f'<div>{"".join(cards)}{note}{diff}<h3>简易预览</h3><div class="md">{review_markdown.render(text)}</div>'
            f'<details><summary>查看 Markdown 源码</summary><pre>{escape(text)}</pre></details>{source}'
            f'</div></div>{figure}</section>')
        reports.append(dict(page=page, questions=len(questions), warnings=warnings,
                            continuation=result.continuation, previous_image=str(work/previous) if previous else None,
                            crop=str(crops[0]) if crops else None, additional_crops=[str(p) for p in crops[1:]]))
        if signature(work, journal, index) != stamp:
            raise ValueError(f"p{page} 生成对照时源稿发生变化，请重新 review")
        records.append((checks / "visual" / (journal.stem + ".json"), dict(signature=stamp, at=now())))
    target = checks / "visual-review.html"
    note_path = work / "draft/review-pages.md"
    hwlib.write_text(note_path, "\n\n".join(markdown).rstrip("\n") + "\n")
    for path, record in records:
        hwlib.write_json(path, record)
    html = panel(sections, pages, live)
    if live:
        return html, reports
    hwlib.write_text(target, html)
    return dict(preview=str(target), markdown=str(note_path), pages=reports)
