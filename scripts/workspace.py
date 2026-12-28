"""Project dashboard for the local studio. The client never supplies file paths."""
from html import escape
from io import BytesIO

import hwlib
import project
import reader
from bundle import release_paths

STATIC = hwlib.SKILL_DIR / "studio"
MODES = {"quick": "快速", "focused": "重点", "full": "完整"}


def navigation(base=None, bound=False, active=None):
    """Keep the common tools on selected-page reviews without project links."""
    links = [("overview", "项目概览", ""),
             ("review", "审核与校对", hwlib.DIRS["checks"] + "/visual-review.html"),
             ("rules", "规则与模块", "rules/" if bound else "")]
    tabs = []
    for key, name, route in links:
        if not base or (not bound and key != "rules"):
            continue
        current = ' aria-current="page"' if key == active else ""
        tabs.append(f'<a href="{base}{route}"{current}>{name}</a>')
    version = escape(project.read(hwlib.SKILL_DIR / "skill.json")["version"])
    return (STATIC / "shell.html").read_text(encoding="utf8").format(
        css=(STATIC / "shell.css").read_text(encoding="utf8"), version=version,
        mark=(STATIC / "w.svg").read_text(encoding="utf8").strip(),
        favicon=f'<link rel="icon" href="{base}w.svg">' if base else "",
        home=f'href="{base}"' if base else "",
        navigation=f'<div role="navigation" aria-label="工作台">{"".join(tabs)}</div>' if tabs else "",
    )


def delivery(work):
    manifest = work / "work/manifest.json"
    if not manifest.is_file() or manifest.resolve() != manifest:
        return None
    data = project.read(manifest)
    if not data.get("released"):
        return None
    return release_paths(work, data)


def launch(work, target):
    if target == "report":
        report = work / "work/review.md"
        if report.resolve() != report:
            raise ValueError("审核报告不可使用链接")
        return reader.open_markdown(report)
    paths = delivery(work)
    if paths and target == "folder":
        return reader.open_folder(paths[0])
    if paths and target == "note":
        return reader.open_markdown(paths[1])
    raise ValueError("未找到可打开的成稿")


def cover(work):
    """An in-memory thumbnail of the first project page, never an arbitrary path."""
    from PIL import Image
    path = work / hwlib.DIRS["pages"] / "page-001.png"
    if path.resolve() != path:
        raise ValueError("页图不可使用链接")
    output = BytesIO()
    with Image.open(path, formats=["PNG"]) as image:
        image.thumbnail((540, 700))
        image.save(output, "PNG")
    return output.getvalue()


def overview(work, toolbar):
    state, fragments, questions = project.inspect(work)
    total, done = len(state["expected"]), len(state["completed"])
    visual = state["visual_review"]
    rule = project.snapshot(work)
    paths = delivery(work)
    published = paths and paths[1].is_file()
    status = "待交付" if state["ready"] else "转录中"
    if published:
        status = "已有成稿"
    if visual["pending"]:
        status = f'待复核 {len(visual["pending"])} 页'
    review = hwlib.DIRS["checks"] + "/visual-review.html"
    entries = []
    for q in questions:
        page = q["page"]
        entries.append(f'<a class="item" href="{review}#p{page}"><span>第 {page} 页</span>'
                       f'<strong>{escape(q["text"])}</strong><i aria-hidden="true">→</i></a>')
    if not entries:
        entries.append('<p class="empty">当前页稿没有标记疑点。</p>')
    if state["incoming"]:
        entries.insert(0, f'<p class="empty">还有 {len(state["incoming"])} 页临时稿待提交。</p>')
    if state["pending"]:
        entries.insert(0, f'<p class="empty">还有 {len(state["pending"])} 页未通过页稿检查。</p>')
    return (STATIC / "workspace.html").read_text(encoding="utf8").format(
        toolbar=toolbar, css=(STATIC / "workspace.css").read_text(encoding="utf8"),
        title=escape(paths[0].name if paths else work.name),
        status=status,
        done=done, total=total, percent=round(100 * done / total),
        rule=escape(rule["name"]), mode=MODES[visual["mode"]],
        checked=len(visual["checked"]),
        doubts=len(questions), figures=sum(len(result.boxes) for _, result in fragments.values()),
        entries="".join(entries), review=review, cover="" if (work / hwlib.DIRS["pages"] / "page-001.png").is_file() else "hidden",
        disabled="" if published else "disabled", report="" if (work / "work/review.md").is_file() else "disabled",
        filename=escape(paths[1].name) if published else "尚未生成成稿",
    )
