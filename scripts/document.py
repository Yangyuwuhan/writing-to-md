"""Compact JSON page -> Markdown. No image IO until materialize() is called."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import annotations as arrows
from bundle import figure_name, math_spans, visible_markdown
import table_sources as ts
import styles

VERSION = 3
META = {"label", "ink", "doubt", "level"}
CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\ud800-\udfff]")
NUMBER = re.compile(r"^(\d+)\.(?=\s|$)")


def parse(raw):
    def unique(pairs):
        values = {}
        for key, value in pairs:
            if key in values:
                raise ValueError(f"重复键 {key}，请将同类块分成两个对象")
            values[key] = value
        return values

    def invalid(token):
        raise ValueError(f"非法数字 {token}")

    try:
        return json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON 第 {exc.lineno} 行第 {exc.colno} 列 {exc.msg}，LaTeX 反斜线要双写") from exc
    except RecursionError as exc:
        raise ValueError("JSON 嵌套过深") from exc


def require(test, path, message):
    if not test:
        raise ValueError(f"{path} · {message}")


def module_key(item, path):
    # Standalone modules named continuation or doubt_box remain valid.
    keys = set(item) - META
    if item.get("continuation") is True:
        keys.remove("continuation")
    if len(keys) > 1:
        keys.discard("doubt_box")
    require("continuation" not in keys or len(keys) == 1, path+".continuation",
            "续写标记只接受 true，不续写时省略该字段")
    require(len(keys) == 1, path, "每块只写一个内容键，其他块放入数组")
    return keys.pop()


def check_box(box, path, name):
    require(isinstance(box, list) and len(box) == 4 and all(type(v) is int for v in box)
            and 0 <= box[0] < box[2] <= 1000 and 0 <= box[1] < box[3] <= 1000,
            path, f"{name}用 [左,上,右,下]，整数 0–1000")


def string(value, path, *, empty=False, lines=False):
    require(isinstance(value, str) and (empty or value.strip()), path, "需要文字")
    require(not CONTROL.search(value), path, "存在控制字符，检查 LaTeX 反斜线是否双写")
    require(lines or "\n" not in value, path, "需要单行文字")
    return value


INK_VALUES = (*styles.INK, "default")


def color_of(obj, path, inherited=None):
    if "ink" not in obj:
        return inherited
    color = obj["ink"]
    require(isinstance(color, str) and color in INK_VALUES, path+".ink", "可选 " + "/".join(INK_VALUES))
    return None if color == "default" else color


def read_page(path, page):
    obj = parse(path.read_text(encoding="utf-8-sig"))
    require(isinstance(obj, dict) and "revision" in obj, path.name, "当前页缺少修订信息")
    return validate_saved(obj, page, path.name)


def validate_saved(obj, page, name):
    keys = {"version", "page", "blocks", "confidence"}
    if isinstance(obj, dict) and "revision" in obj:
        from revisions import encoded
        keys.update(("revision", "at", "event", "sha256"))
        if "source_sha256" in obj:
            keys.add("source_sha256")
        if obj.get("event") == "restore":
            keys.add("restored_from")
        require(type(obj["revision"]) is int and obj["revision"] > 0, name, "修订号无效")
        digest = hashlib.sha256(encoded({k:v for k,v in obj.items() if k != "sha256"})).hexdigest()
        require(obj.get("sha256") == digest, name, "页稿校验失败，请从原稿或历史版本恢复")
    require(isinstance(obj, dict) and set(obj) == keys,
            name, "逐页文档须有 version、page、blocks、confidence")
    require(type(obj["version"]) is int and obj["version"] == VERSION, name, "不支持的文档版本")
    require(type(obj["page"]) is int and 0 < obj["page"] == page, name, "页号不符")
    require(isinstance(obj["blocks"], list), name, "blocks 需要块数组")
    value = obj["confidence"]
    require(value is None or (type(value) in (int, float) and 0 <= value <= 1), name, "置信度无效")
    return obj


class Page:
    def __init__(self, blocks, profile, page=1):
        self.page = page
        self.style = profile
        self.modules = {m["id"]: m for m in profile["modules"]}
        self.continuation = False
        self.warnings = []
        self.questions = []
        self.counts = Counter()
        self.boxes = {}
        self.crop_names = {}
        self.crop_refs = {}
        self.figure_boxes = set()
        self.notes = arrows.Notes(page, blocks)
        body = self.sequence(blocks, "blocks", None, 0)
        self.markdown = "\n\n".join([body, *self.notes.definitions])
        if any((r-l)*(b-t) >= 750000 for l,t,r,b in self.boxes.values()):
            self.warn("裁图覆盖至少四分之三页，请核对是否漏转文字或表格")
        if not self.boxes and re.search(r"如图|见图|如右图|如左图|如上图|如下图", self.markdown):
            self.warn("正文引用图但没有裁图，请核对原稿")

    def warn(self, message):
        if message not in self.warnings:
            self.warnings.append(message)

    def sequence(self, blocks, path, ink, depth):
        require(depth <= 12, path, "块嵌套超过 12 层")
        require(isinstance(blocks, list) and (blocks or depth == 0), path, "需要块数组，空白页用 []")
        parts, inserts = [], {}
        source = None
        for n, item in enumerate(blocks):
            here = f"{path}[{n}]"
            if not (isinstance(item, dict) and "annotation" in item and "target" in item):
                rendered = self.block(item, here, ink, depth)
                parts.append(rendered)
                anchor = len(parts) - 1
                source = item
                if isinstance(item, dict):
                    key = module_key(item, here)
                    source = item[key] if self.modules[key]["type"] not in ("table", "image") else None
                continue

            target = string(item["target"], here+".target").strip()
            string(item["annotation"], here+".annotation", lines=True)
            spans = list(math_spans(visible_markdown(target)))
            require("$" not in target or (spans == [(0, len(target))] and not target.startswith("$$")),
                    here+".target", "数学子式用一对 $ 包围，不能混写正文")
            require("[^" not in target and "【【" not in target, here+".target", "目标只照录原词或数学子式")
            self.inline(target, here+".target", None)
            # Consecutive notes share one sibling, including inside a solution.
            note = {k: v for k, v in item.items() if k != "target"}
            note.setdefault("label", "")
            position = None
            if isinstance(source, str) and source:
                plain = styles.render(source, None, "none")
                position = arrows.locate(rendered, target, plain)
            if position is None:
                self.warn(f"{here} 箭头目标「{target}」在前一块无法唯一定位，已保留旁批，请核对原稿")
                parts.append(self.block(note, here, ink, depth))
                continue
            body = self.block(note, here, ink, depth, footnote=True)
            marker = self.notes.add(target, body)
            offset, display = position
            # Match all arrows against the original block. Coalesce notes on
            # the same formula in source order, then insert from right to left.
            inserts.setdefault((anchor, offset), "\n\n" if display else "")
            inserts[anchor, offset] += marker
        for (index, offset), markers in sorted(inserts.items(), reverse=True):
            text = parts[index]
            parts[index] = text[:offset] + markers + text[offset:]
        return "\n\n".join(part for part in parts if part)

    def inline(self, value, path, ink, *, math=False):
        if ink or "【【" in value:
            self.counts["ink"] += 1
        try:
            return styles.render(value, ink, self.style["color"], math=math)
        except ValueError as exc:
            raise ValueError(f"{path} · {exc}") from exc

    def source_table(self, value, path, ink):
        if isinstance(value, list):
            self.counts["image"] += 1
            return self.image(value, path)
        raw = string(value, path, lines=True).strip("\n")
        if raw.startswith("~~~") or raw.startswith("```"):
            fence = raw[:3]
            require(raw.startswith(fence+"mermaid\n") and raw.endswith("\n"+fence), path, "仅支持完整 Mermaid 围栏")
            raw = raw[len(fence+"mermaid\n"):-4]
        if ts.FLOW.match(raw):
            self.counts["mermaid"] += 1
            if ink:
                self.warn("Mermaid 保留原始流程代码，笔色保存在源稿")
            return "```mermaid\n" + ts.flowchart(raw) + "\n```"
        if raw.lower().startswith("<table"):
            ts.validate_html(raw)
            require(not re.search(r"<span\b", raw, re.I), path, "HTML 单元格请用【【red:原文】】标色")

            def cell(m):
                pieces = re.split(r"(<br\s*/?>)", m[2], flags=re.I)
                return m[1] + "".join(s if i % 2 else self.inline(s, path, ink)
                                      for i, s in enumerate(pieces)) + m[3]

            return ts.validate_html(re.sub(r"(<t[dh]\b[^>]*>)(.*?)(</t[dh]>)", cell, raw, flags=re.I|re.S))
        if raw.startswith("$") and raw.endswith("$") and raw[1:-1].strip().startswith(r"\begin{array}"):
            raw = raw[1:-1].strip()
        if raw.lstrip().startswith((r"\begin{array}", "$$")):
            tex = ts.array_source(raw.strip())
            match = ts.ARRAY.fullmatch(tex)
            pieces = re.split(r"(\\\\|\\hline\b|(?<!\\)&)", match[2])
            body = "".join(s if i % 2 or not s.strip() else self.inline(s, path, ink, math=True)
                           for i, s in enumerate(pieces))
            return "$$\n" + tex[:match.start(2)] + body + tex[match.end(2):] + "\n$$"
        return ts.pipe_table(raw, lambda cell: self.inline(cell, path, ink))

    def image(self, box, path):
        check_box(box, path, "裁图")
        name = self.crop_names.setdefault(tuple(box), figure_name(self.page, len(self.boxes)+1))
        self.boxes[name] = box
        self.crop_refs.setdefault(name, []).append(box)
        return f"![图 p{self.page}-{self.counts['image']}](figures/{name})"

    def block(self, item, path, inherited, depth, *, footnote=False):
        if isinstance(item, str):
            item = {"text": item}
        require(isinstance(item, dict), path, "块须为字符串或单键对象")
        key = module_key(item, path)
        require(key in self.modules and key not in {"old", "figure", "math"}, path, f"未启用或未知模块 {key}")
        module = self.modules[key]
        kind = module["type"]
        require("level" not in item or kind == "heading", path, "仅 heading 可指定 level")
        continuing = item.get("continuation") is True
        if continuing:
            require(path == "blocks[0]" and kind in ("text", "content"), path+".continuation",
                    "只有页稿数组的第一个块可标记续写，且须为正文或语义块")
            self.continuation = True
        sub = path+"."+key
        value = item[key]
        ink = color_of(item, path, inherited)
        self.counts[key] += 1
        if key != kind and kind in ("image", "table"):
            self.counts[kind] += 1
        located = "doubt_box" in item and key != "doubt_box"
        if located:
            require("doubt" in item, path+".doubt_box", "疑点框需要同时填写 doubt")
            check_box(item["doubt_box"], path+".doubt_box", "疑点框")
        if "doubt" in item:
            note = string(item["doubt"], path+".doubt", lines=True)
            question = dict(page=self.page, kind="doubt", text=note, path=path)
            if located:
                question["box"] = item["doubt_box"]
            self.questions.append(question)
        original = item.get("label")
        label = (original or "") if continuing else styles.resolve_label(module, original)
        if "label" in item:
            string(original, path+".label", empty=True)
            if original and original != label:
                self.inline(original, path+".label", None)
        if label:
            label = self.inline(NUMBER.sub(r"\1\\.", label), path+".label", ink)
        if kind == "image":
            body = self.image(value, sub)
            self.figure_boxes.add(tuple(value))
        elif kind == "table":
            try:
                body = self.source_table(value, sub, ink)
            except ValueError as exc:
                if str(exc).startswith(sub):
                    raise
                raise ValueError(f"{sub} · {exc}") from exc
        elif kind == "content" and isinstance(value, list):
            body = self.sequence(value, sub, ink, depth+1)
        else:
            if kind == "text" and value == "" and "doubt" in item:
                return ""
            string(value, sub, lines=kind != "heading")
            require(not re.search(r"(?im)^\s*(?:`{3,}|~{3,})\s*mermaid\b", value), sub, "流程图请使用 table")
            require(not re.search(r"(?m)^\s*\|?\s*:?-{3,}:?\s*\|", value), sub, "表格请使用 table")
            body = self.inline(value, sub, ink)
            if kind == "heading":
                level = item.get("level", 2)
                require(type(level) is int and 2 <= level <= 4, path+".level", "需为 2–4")
                body = "#" * level + " " + body
            elif kind == "text":
                body = NUMBER.sub(r"\1\\.", body)
        if footnote:
            return (f"**{label}**　" if label else "") + body
        return styles.wrap(module, label, body) if body else ""

    def crop_pixels(self, size):
        from crop import MAX_PIXELS
        result = {}
        for name, box in self.boxes.items():
            x, y, right, bottom = [v * size[i % 2] // 1000 for i, v in enumerate(box)]
            require(0 < (right-x)*(bottom-y) <= MAX_PIXELS, name, "裁图尺寸无效")
            result[name] = (x, y, right, bottom)
        return result

    def materialize(self, work: Path, figures=None):
        if not self.boxes:
            return
        from PIL import Image
        import hwlib
        work = work.resolve()
        figures = figures or work / hwlib.DIRS["draft"] / "figures"
        require(figures.resolve() == figures and figures.is_relative_to(work), str(figures), "无效裁图目录")
        figures.mkdir(parents=True, exist_ok=True)
        with Image.open(work/hwlib.DIRS["pages"]/f"page-{self.page:03d}.png") as image:
            for name, box in self.crop_pixels(image.size).items():
                target = figures / name
                temp = target.with_suffix(".tmp")
                try:
                    image.crop(box).save(temp, "PNG")
                    temp.replace(target)
                finally:
                    temp.unlink(missing_ok=True)


def preview(source, profile, *, supplied=()):
    result = Page(parse(source), profile)
    if result.boxes.keys() - set(supplied):
        result.warn("试排仅显示裁图引用，实际裁图在项目中生成")
    return result.markdown, result.warnings
