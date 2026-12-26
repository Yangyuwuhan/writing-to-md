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
from project import questions_text, page_index, page_warnings
from revisions import Journal, encoded, now


def file_hash(path):
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def signature(work, journal):
    names = [journal.folder / name for name in journal.names]
    names += [work / "rule/rule.json", work / "pages" / (journal.stem + ".png")]
    return dict(revision=max(journal.versions(), default=0),
                files={p.name: file_hash(p) if p.exists() else None for p in names})


def load_record(path):
    try:
        data = json.loads(path.read_bytes())
        return data if isinstance(data, dict) else {}
    except (ValueError, OSError):
        return {}


def state(work, pages, mode, focus):
    checked, pending = [], []
    for page in pages:
        journal = Journal(work, page)
        record = load_record(journal.root / "checked.json")
        if record.get("signature") and record["signature"] == signature(work, journal):
            checked.append(page)
        else:
            pending.append(page)
    required = pages if mode == "full" else focus if mode == "focused" else []
    return dict(mode=mode, checked=checked, unreviewed=pending, required=required,
                pending=[p for p in required if p not in checked])


def confirm(work, pages):
    records = []
    for page in pages:
        journal = Journal(work, page)
        observed = load_record(work / "checks" / "visual" / (journal.stem + ".json"))
        if observed.get("signature") != signature(work, journal):
            raise ValueError(f"p{page} 未生成对照，或源稿、样式、原图已变。请重新 review 并看图复核")
        records.append((journal.root / "checked.json", dict(observed, checked_at=now())))
    for path, record in records:
        hwlib.write_json(path, record)
    return dict(checked=pages)


HEADER = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'">
<title>逐页对照</title>
<style>
body{margin:0 auto;background:#f4f6f7;color:#132c39;font:16px/1.6 system-ui,sans-serif;max-width:1680px}
header,section,nav{padding:1rem 2vw} section{background:white;margin:1em 0;scroll-margin-top:4rem}
a{color:#075c70}nav{background:#e1efec;position:sticky;top:0;z-index:2;max-height:5em;overflow:auto}
nav a{display:inline-block;padding:0 10px}
h1,h2,h3{margin:.25em 0} h3{font-size:1em}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:2vw;align-items:start}
.pair>*{min-width:0;max-height:85vh;overflow:auto}
img{display:block;width:100%;height:auto}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:15px/1.7 monospace}
aside{border-left:4px solid #ce7623;background:#fff7ea;padding:.5em 1em;margin:.5em 0}
details{margin:.75em 0}summary{cursor:pointer}figure{margin:1em 0}
ins,del{text-decoration:none}ins{color:#076146;background:#e4f5ee}del{color:#912a29;background:#fcebe6}
@media(max-width:820px){.pair{display:block}.pair>*{max-height:none}}
</style><header><h1>逐页对照</h1>点击原图可放大。右侧保留 Markdown 源码，逐字核对符号、标签和笔色。
对照页是生成时的快照。修订后重新生成，只有实际看图复核过的页才能登记。</header>"""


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


def preview(work: Path, pages, style):
    index = page_index(work)
    sections, reports, records = [], [], []
    checks = work / "checks"
    for page in pages:
        journal = Journal(work, page)
        stamp = signature(work, journal)
        path = journal.path
        doc = document.read_page(path, page)
        result = document.Page(doc["blocks"], style, page)
        counts, text = result.counts, result.markdown
        warnings = page_warnings(index, page, result, doc)
        raw = encoded(doc["blocks"]).decode("utf-8")
        from crop_review import sheets
        result.materialize(work)
        crops = sheets(work, page, result.boxes)
        questions = result.questions
        hints = reminders(text, counts) + warnings
        image = f"../pages/{journal.stem}.png"
        links = f'<a href="{image}"><img loading="lazy" src="{image}" alt="原稿第 {page} 页"></a>'
        tags = " · ".join(f"{k} × {v}" for k, v in counts.items())
        alerts = "".join(f"<li>{escape(h)}</li>" for h in hints)
        note = f"<aside><ul>{alerts}</ul></aside>" if alerts else ""
        if questions:
            note += f"<pre>{escape(questions_text(questions))}</pre>"
        source = f"<details><summary>查看 JSON 源稿</summary><pre>{escape(raw)}</pre></details>" if raw else ""
        diff = changes(journal, stamp, raw)
        figure = ""
        for crop in crops:
            src = crop.relative_to(checks).as_posix()
            figure += ('<figure><h3>左侧为原图与选框，右侧为实际裁图。逐个核对边缘、标签和邻行文字。</h3>'
                       f'<a href="{src}"><img loading="lazy" src="{src}" alt="裁图对照"></a></figure>')
        sections.append(f'<section id="p{page}"><h2>第 {page} 页 · 待确认 {len(questions)} 项</h2>'
                        f'<div>{escape(tags)}</div><div class="pair">{links}<div>{note}'
                        f'{diff}<pre>{escape(text)}</pre>{source}</div></div>{figure}</section>')
        reports.append(dict(page=page, questions=len(questions), warnings=warnings,
                            crop=str(crops[0]) if crops else None,
                            additional_crops=[str(path) for path in crops[1:]]))
        if signature(work, journal) != stamp:
            raise ValueError(f"p{page} 生成对照时源稿发生变化，请重新 review")
        records.append((checks / "visual" / (journal.stem + ".json"), dict(signature=stamp, at=now())))
    nav = " ".join(f'<a href="#p{p}">{p}</a>' for p in pages)
    target = checks / "visual-review.html"
    hwlib.write_text(target, HEADER + "<nav>" + nav + "</nav>" + "\n".join(sections) + "</html>\n")
    for path, record in records:
        hwlib.write_json(path, record)
    return dict(preview=str(target), pages=reports)
