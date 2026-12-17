"""Compact JSON page -> Markdown. No image IO until materialize() is called."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import hwlib
import table_sources as ts
from math_tables import format_rows
import rulebook
import styles

VERSION = 1
BASE = ("text", "heading", "math", "table", "image")
META = ("label", "ink", "doubt", "old")
RESERVED = {*BASE, *META, "level"}
RAW = re.compile(r"<!--|-->|<\s*/?(?:span|table|br|font)\b|!\[.*?\]\(|\\wtmInk\b", re.I)
PIPE = re.compile(r"(?m)^\s*\|?\s*:?-{3,}:?\s*\|")
CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\ud800-\udfff]")
NUMBER = re.compile(r"^(\d+)\.(?=\s|$)")


LOCAL_INK = re.compile(r"【([a-z]+)[:：]")


def balanced(tex, path):
    balance = 0
    for token in re.findall(r"\\.|[{}]", tex):
        balance += (token == "{") - (token == "}")
        require(balance >= 0, path, "公式花括号不匹配")
    require(not balance, path, "公式花括号不匹配")


def key_for(key):
    # Leave v2 custom IDs usable even if a later structural field has the same name.
    return "@" + key if key in RESERVED else key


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


def string(value, path, *, empty=False, lines=False):
    require(isinstance(value, str) and (empty or value.strip()), path, "需要文字")
    require(not CONTROL.search(value), path, "存在控制字符，检查 LaTeX 反斜线是否双写")
    require(lines or "\n" not in value, path, "请拆为独立块，检查 \\n 是否应写为 \\\\n")
    require(not RAW.search(value), path, "请用 JSON 属性、table 或 image 表达结构，勿嵌入 HTML 或图片路径")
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
    return validate_saved(obj, page, path.name)


def validate_saved(obj, page, name):
    require(isinstance(obj, dict) and set(obj) == {"version", "page", "blocks", "confidence"},
            name, "逐页文档须有 version、page、blocks、confidence")
    require(type(obj["version"]) is int and obj["version"] == VERSION, name, "不支持的文档版本")
    require(type(obj["page"]) is int and 0 < obj["page"] == page, name, "页号不符")
    value = obj["confidence"]
    require(value is None or (type(value) in (int, float) and 0 <= value <= 1), name, "置信度无效")
    return obj


class Page:
    def __init__(self, blocks, style, page=1):
        self.page = page
        self.style = style
        self.warnings = []
        self.wrap, self.inks, self.math_color, self.warn = styles.formatters(style, self.warnings)
        self.modules = {key_for(k): k for k in rulebook.catalog(style)}
        self.counts = Counter()
        self.boxes = {}
        self.figure_boxes = set()
        self.markdown = self.sequence(blocks, "blocks", None, 0)
        if self.style["options"]["table"] != "image" and any(
                (right-left)*(bottom-top) >= 750000 for left, top, right, bottom in self.boxes.values()):
            self.warn("裁图覆盖至少四分之三页。请确认文字和可读表格已转录，分布律可用 table 数学数组，原图只作补充")
        if not self.boxes and re.search(r"如图|见图|如右图|如左图|如上图|如下图", self.markdown):
            self.warn("正文引用图但没有裁图。核对原稿，漏图请补 image 后重交")
        if re.search(r"【[^】\n]{0,30}(?:待核|待补|略去)[^】\n]*】", self.markdown):
            self.warn("发现待核占位，逐式复核。局部用 **?** 和 doubt，整段不清时附局部裁图")
        if blocks and not (set(self.counts) - {"text"}):
            self.warn("本页只有普通文字，若有题解、表格、标题或笔色，请确认是否漏标")

    def sequence(self, blocks, path, ink, depth):
        require(depth <= 12, path, "块嵌套超过 12 层")
        require(isinstance(blocks, list) and (blocks or depth == 0), path, "需要块数组，空白页用 []")
        return "\n\n".join(self.block(item, f"{path}[{n}]", ink, depth)
                           for n, item in enumerate(blocks))

    def inline(self, data, path, ink, *, cell=False):
        if isinstance(data, list):
            require(data, path, "行内片段不能为空")
            return "".join(self.piece(p, f"{path}[{i}]", ink, cell) for i, p in enumerate(data))
        return self.piece(data, path, ink, cell)

    def piece(self, value, path, ink, cell):
        if isinstance(value, dict):
            require("text" in value and set(value) <= {"text", "ink"}, path, "行内对象用 text、ink")
            ink = color_of(value, path, ink)
            value = value["text"]
        if isinstance(value, str) and "\n" in value:
            if PIPE.search(value) or all("|" in row for row in value.strip().splitlines()):
                raise ValueError(path + r' · 请把表格原样放进 {"table":"甲|乙\n1|2"}，勿改成段落')
            if not cell:
                raise ValueError(path + r' · 多行逐段写入数组，例如 {"solution":["第一行","第二行"]}，保留全部步骤。LaTeX 反斜线双写')
        text = string(value, path, empty=cell or isinstance(value, str) and value.isspace())
        require(not PIPE.search(text), path, "表格请使用 table 二维数组")
        require("$$" not in text or (cell and re.fullmatch(r"\$\$[^$]+\$\$", text)), path,
                "独立公式请使用 math，行内公式使用 $...$")
        visible = hwlib.mask_code(text)
        require(len(re.findall(r"(?<!\\)\$", visible)) % 2 == 0, path, "行内公式未闭合")
        return self.local_ink(text, path, ink)

    def local_ink(self, text, path, ink, *, math=False):
        visible = text if math else hwlib.mask_code(text, preserve_offsets=True)
        parts, pending = [], []
        start, inside = 0, math
        for match in LOCAL_INK.finditer(visible):
            color = match[1]
            require(color in INK_VALUES, path, "未知局部笔色 " + color)
            require(match.start() >= start, path, "局部笔色不可嵌套")
            end = visible.find("】", match.end())
            require(end >= 0, path, "局部笔色缺少右括号 】")
            raw = text[match.end():end]
            require(raw.strip() and "【" not in raw, path, "局部笔色内容为空或包含嵌套括号")
            prefix = visible[start:match.start()]
            pending.append(text[start:match.start()])
            if not math and len(re.findall(r"(?<!\\)\${1,2}", prefix)) % 2:
                inside = not inside
            if inside:
                require("$" not in raw, path, "局部笔色不能跨出公式")
                balanced(raw, path)
                if color == "default":
                    require(not ink, path, "彩色公式内恢复默认色请对完整公式使用【default:$...$】，或改用 math 片段数组")
                    pending.append(raw)
                else:
                    self.counts["ink"] += 1
                    pending.append(self.math_color(color, raw))
            else:
                require(len(re.findall(r"(?<!\\)\${1,2}", raw)) % 2 == 0, path, "局部笔色须包含完整公式")
                parts.append(self.paint_text("".join(pending), path, ink))
                pending.clear()
                parts.append(self.paint_text(raw, path, color))
            start = end + 1
        pending.append(text[start:])
        tail = "".join(pending)
        if math:
            return tail
        parts.append(self.paint_text(tail, path, ink))
        return "".join(parts)

    def paint_text(self, text, path, ink):
        if not ink or ink == "default" or not text.strip():
            return text
        self.counts["ink"] += 1
        marked = f"<!-- ink:{ink} -->{text}<!-- /ink -->"
        try:
            return self.inks(marked, marked, self.page, False)
        except ValueError as exc:
            raise ValueError(f"{path} · {exc}") from exc

    def equation(self, value, path, ink):
        pieces = value if isinstance(value, list) else [value]
        require(pieces, path, "公式不可为空")
        parts = []
        for i, piece in enumerate(pieces):
            p = f"{path}[{i}]" if isinstance(value, list) else path
            color = ink
            if isinstance(piece, dict):
                require("text" in piece and set(piece) <= {"text", "ink"}, p, "局部着色用 text、ink")
                color = color_of(piece, p, ink)
                piece = piece["text"]
            tex = string(piece, p, lines=True)
            require("$" not in tex, p, "math 内不用美元符号")
            require(not re.search(r"\n(?:eq|e\b|abla|u\b|eg|ot|ewcommand|orm|atural)", tex), p,
                    "疑似 LaTeX 被解析为换行，请双写反斜线")
            tex = self.local_ink(tex, p, color, math=True)
            if color:
                self.counts["ink"] += 1
                tex = self.math_color(color, tex)
            parts.append(tex)
        tex = "".join(parts)
        balanced(tex, path)
        return tex

    def source_table(self, value, path, ink):
        if isinstance(value, list) and value and type(value[0]) is int:
            self.counts["image"] += 1
            return self.image(value, path)
        if not isinstance(value, str):
            return self.table(value, path, ink)
        raw = value.strip()
        require(raw and not CONTROL.search(raw), path, "源码为空或含控制字符，检查 JSON 反斜线")
        if raw.startswith("```mermaid\n") and raw.endswith("\n```"):
            raw = raw.removeprefix("```mermaid\n").removesuffix("\n```").strip()
        if ts.FLOW.match(raw):
            raw = "\n".join(line.rstrip() for line in raw.splitlines())
            self.counts["mermaid"] += 1
            if ink:
                self.warn("Mermaid 保留原始流程代码，笔色保存在源稿")
            return "```mermaid\n" + ts.flowchart(raw) + "\n```"
        if raw.lower().startswith("<table"):
            ts.validate_html(raw)
            require(not re.search(r"<span\b", raw, re.I), path, "HTML 单元格请用【red:原文】标色")
            def cell(m):
                pieces = re.split(r"(<br\s*/?>)",m[2],flags=re.I)
                return m[1] + "".join(s if i % 2 else self.inline(s.strip().replace("\n", " "), path, ink, cell=True)
                                        for i,s in enumerate(pieces)) + m[3]
            raw = re.sub(r"(<t[dh]\b[^>]*>)(.*?)(</t[dh]>)",cell,raw,flags=re.I|re.S)
            if "$" in raw:
                self.warn("合并表内公式依赖阅读器，无法显示时请附原图")
            return ts.validate_html("\n".join(line.rstrip() for line in raw.splitlines()))
        if raw.startswith("$") and raw.endswith("$") and raw[1:-1].strip().startswith(r"\begin{array}"):
            raw = raw[1:-1].strip()
        if raw.startswith((r"\begin{array}", "$$")):
            raw = "\n".join(line.rstrip() for line in raw.splitlines())
            tex = ts.array_source(raw)
            string(tex, path, lines=True)
            balanced(tex, path)
            return "$$\n" + self.array_ink(tex, path, ink) + "\n$$"
        return self.table(ts.pipe_rows(raw), path, ink, source=True)

    def array_ink(self, tex, path, ink):
        def paint(m):
            raw = m[2].strip()
            if not raw:
                return m[0]
            result = self.local_ink(raw, path, ink, math=True)
            if ink:
                self.counts["ink"] += 1
                result = self.math_color(ink, result)
            return m[1] + (" " if m[1] == r"\hline" else "") + result
        if not ink and "【" not in tex:
            return tex
        match = ts.ARRAY.fullmatch(tex)
        body = re.sub(r"(^|(?<!\\)&|\\\\|\\hline)((?:(?!\\\\|\\hline|(?<!\\)&).)*)",
                      paint, match[2], flags=re.S)
        return tex[:match.start(2)] + body + tex[match.end(2):]

    def table_cell(self, cell, path, ink, mode):
        if mode == "array":
            # Accept old distribution shorthand without treating prose as TeX.
            value = cell.get("text") if isinstance(cell, dict) and set(cell) <= {"text", "ink"} else cell
            if isinstance(value, str) and re.fullmatch(r"[A-Za-z]|[+-]?\d+(?:\.\d+|/\d+)?|\$[^$\n]+\$", value):
                if isinstance(cell, dict):
                    ink = color_of(cell, path, ink)
                tex = value[1:-1] if value.startswith("$") else value
                return "$" + self.equation(tex, path, ink) + "$"
        return self.inline(cell, path, ink, cell=True)

    def table(self, data, path, ink, source=False):
        require(isinstance(data, list) and len(data) >= 2, path, "表头与数据至少两行")
        cfg = self.style["options"]
        mode = cfg["table"]
        if source and mode == "auto":
            mode = "pipe"
        rows = []
        for i, row in enumerate(data):
            here = f"{path}[{i}]"
            require(isinstance(row, list) and row, here, "需要非空单元格数组")
            require(not rows or len(row) == len(rows[0]), here, "列数与首行不符，空格用空字符串")
            rows.append([self.table_cell(cell, f"{here}[{j}]", ink, mode) for j, cell in enumerate(row)])
        return format_rows(rows, mode, cfg["reader"], self.warn)

    def image(self, box, path):
        require(isinstance(box, list) and len(box) == 4 and all(type(v) is int for v in box)
                and 0 <= box[0] < box[2] <= 1000 and 0 <= box[1] < box[3] <= 1000,
                path, "裁图用 [左,上,右,下]，整数 0–1000")
        digest = hashlib.sha256(str(box).encode()).hexdigest()[:12]
        name = f"page-{self.page:03d}-crop-{digest}.png"
        self.boxes[name] = box
        return f"![图 p{self.page}-{self.counts['image']}](figures/{name})"

    def block(self, item, path, inherited, depth):
        if isinstance(item, str):
            item = {"text": item}
        require(isinstance(item, dict), path, "块须为字符串或单键对象")
        keys = set(item) - set(META) - {"level"}
        require(len(keys) == 1, path, "每块只写一个内容键，其他块放入数组")
        key = keys.pop()
        require(key in BASE or key in self.modules, path, f"未知模块 {key}，请运行 rules.py schema")
        require("level" not in item or key == "heading", path, "仅 heading 可指定 level")
        sub = path+"."+key
        value = item[key]
        ink = color_of(item, path, inherited)
        self.counts[key] += 1
        label = string(item.get("label", ""), path+".label", empty=True)
        module = "figure" if key == "image" else self.modules.get(key)
        if module:
            label = rulebook.resolve_label(self.style, module, label if "label" in item else None)
        if label:
            label = self.inline(NUMBER.sub(r"\1\\.", label), path+".label", ink)
        if key == "math":
            body = "$$\n" + self.equation(value, sub, ink) + "\n$$"
        elif key == "image":
            require("ink" not in item, path, "图片保留原色，无需 ink")
            body = self.image(value, sub)
            self.figure_boxes.add(tuple(value))
            body = self.wrap("figure", label, body)
            label = ""
        elif key == "table":
            try:
                body = self.source_table(value, sub, ink)
            except ValueError as exc:
                if str(exc).startswith(sub):
                    raise
                raise ValueError(f"{sub} · {exc}") from exc
        elif key == "heading":
            level = item.get("level", self.style["options"].get("headingLevel", 2))
            require(type(level) is int and 2 <= level <= 4, path+".level", "需为 2–4")
            body = "#" * level + " " + self.inline(value, sub, ink)
        elif key == "text":
            body = self.inline(value, sub, ink)
            require(body.strip(), sub, "空白页用 []")
            body = NUMBER.sub(r"\1\\.", body)
        else:
            if isinstance(value, list):
                body = self.sequence(value, sub, ink, depth+1)
            else:
                body = self.inline(value, sub, ink)
                require(body.strip(), sub, "缺少正文")
            body = self.wrap(self.modules[key], label, body)
            label = ""
        if label:
            body = label + "\n\n" + body
        for field, title in (("old", "原读法"), ("doubt", "存疑")):
            if field in item:
                note = string(item[field], path+"."+field)
                body += f"\n\n<!-- {title}: {note} -->"
        return body

    def materialize(self, work: Path):
        if not self.boxes:
            return
        from PIL import Image
        from crop import output_path, MAX_PIXELS
        with Image.open(work/"pages"/f"page-{self.page:03d}.png") as image:
            for name, box in self.boxes.items():
                target = output_path(work, "draft/figures/"+name)
                target.parent.mkdir(parents=True, exist_ok=True)
                x, y, right, bottom = [v * image.size[i % 2] // 1000 for i, v in enumerate(box)]
                require(0 < (right-x)*(bottom-y) <= MAX_PIXELS, name, "裁图尺寸无效")
                temp = target.with_suffix(".tmp")
                try:
                    image.crop((x, y, right, bottom)).save(temp, "PNG")
                    temp.replace(target)
                finally:
                    temp.unlink(missing_ok=True)


def preview(source, rule):
    data = parse(source)
    if isinstance(data, dict):
        page = data.get("page")
        validate_saved(data, page, "document")
        result = Page(data["blocks"], rule, page)
    else:
        result = Page(data, rule)
    if result.boxes:
        result.warn("试排仅显示裁图引用，实际裁图在项目中生成")
    return result.markdown, result.warnings
