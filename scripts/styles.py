"""Render semantic Markdown. Only explicit annotations affect the output."""
import re

import hwlib
from math_tables import grid
from rulebook import PRESETS, ancestors, catalog, profile, resolve_label  # v1 callers also use PRESETS and profile

INK = dict(red="C00000", blue="1F6FEB", green="2E7D32", orange="E65100", purple="6A1B9A", gray="6B6B6B")
BLOCK = re.compile(r"<!-- wtm:([a-z][a-z0-9_-]*)(?: (.*?))? -->")
END = re.compile(r"<!-- /wtm:([a-z][a-z0-9_-]*) -->")
PAINT = re.compile(r"<!-- ink:(\w+) -->(.+?)<!-- /ink -->")
FORMULA = re.compile(r"(\$\$.+?\$\$|\$[^$\n]+\$)")


def partial_color_pattern():
    # Bounded brace nesting covers fractions, powers and subscripts on one line.
    atom = r"(?:\\[^\n]|[^\\{}$\n])"
    group = atom
    for _ in range(8):
        group = atom[:-1] + r"|\{" + group + r"*\})"
    return re.compile(r"\\wtmInk\{([a-z]+)\}\{(" + group + r"+)\}")


PART = partial_color_pattern()


def checked_profile(data):
    rule = profile(data)
    for key, item in catalog(rule).items():
        try:
            render(item["example"].replace("\r\n", "\n"), rule)
        except ValueError as exc:
            raise ValueError(f"{key} 示例有误，{exc}") from exc
    return rule


def formatters(style, warnings):
    cfg, templates = style["options"], style["templates"]
    modules, enabled = catalog(style), set(style["enabled"])

    def warn(msg):
        if msg not in warnings:
            warnings.append(msg)

    def color_mode():
        if cfg["color"] == "markers":
            return "markers"
        if cfg["color"] == "none":
            return "none"
        if cfg["color"] == "block":
            if cfg["reader"] == "basic":
                warn("默认着色保留原笔色，通用阅读器可能无法显示 span 内的公式")
            return "block"
        if cfg["reader"] == "basic":
            warn("通用模式不着色，笔迹颜色保留在源稿中")
            return "none"
        if cfg["color"] == "full" and cfg["reader"] != "enhanced":
            warn("公式单独着色需要增强阅读器，已改用整段同色")
            return "block"
        return cfg["color"]

    def colored_math(color, value):
        if color not in INK:
            raise ValueError("未知公式颜色 " + color)
        # Standalone math and explicit subexpressions have no inline parent.
        mode = color_mode()
        if mode == "markers":
            return f"【{color}:{value}】"
        if mode == "block":
            return r"\textcolor{#" + INK[color] + "}{" + value + "}"
        if mode == "full":
            return r"\textcolor{" + color + "}{" + value + "}"
        return value

    def paint(match):
        color, raw = match.groups()
        if color not in INK or "<!--" in raw or "\x60" in raw:
            raise ValueError("颜色需使用六色名称，范围内限文字和完整公式")
        mode = color_mode()
        if mode == "none":
            return raw
        if mode == "markers":
            return f"【{color}:{raw}】"
        if mode == "block":
            if "$" in FORMULA.sub("", raw):
                raise ValueError("着色范围须包含完整公式")
            # Keep inline math and punctuation in a single inheritable color run.
            # Display equations must retain their own Markdown delimiters.
            chunks = re.split(r"(\$\$.+?\$\$)", raw)
            return "".join(
                "$$" + colored_math(color, part[2:-2]) + "$$" if i % 2 else
                f'<span style="color:#{INK[color]}">{part}</span>' if part.strip() else part
                for i, part in enumerate(chunks)
            )
        result = []
        for i, part in enumerate(FORMULA.split(raw)):
            if i % 2:
                d = "$$" if part.startswith("$$") else "$"
                part = d + colored_math(color, part[len(d):-len(d)]) + d
            elif "$" in part:
                raise ValueError("着色范围须包含完整公式")
            elif part.strip():
                part = f'<span style="color:#{INK[color]}">{part}</span>'
            result.append(part)
        return "".join(result)

    def inks(raw, visible, n, display):
        # Work in original offsets, leaving even literal syntax in code intact.
        matches = list(PAINT.finditer(visible)) + list(PART.finditer(visible))
        if any(token in PART.sub("", PAINT.sub("", visible)) for token in
               ("<!-- ink:", "<!-- /ink", r"\wtmInk")):
            raise ValueError(f"第 {n} 行颜色标记不完整或花括号过深")
        right = len(raw)
        for match in sorted(matches, key=lambda m: -m.start()):
            if match.end() > right or raw[match.start():match.end()] != match[0]:
                raise ValueError(f"第 {n} 行颜色范围不能重叠或包含代码")
            inside = display ^ (len(re.findall(r"(?<!\\)\${1,2}", visible[:match.start()])) % 2 == 1)
            if match.re is PART:
                if r"\wtmInk" in match[2]:
                    raise ValueError(f"第 {n} 行不支持嵌套着色")
                if not inside:
                    raise ValueError(f"第 {n} 行局部颜色只能用于公式内部")
                value = colored_math(*match.groups())
            else:
                if inside:
                    raise ValueError(f"第 {n} 行不要在公式内部添加 HTML 颜色注释")
                value = paint(match)
            raw = raw[:match.start()] + value + raw[match.end():]
            right = match.start()
        return raw

    def wrap(key, label, content):
        if key == "table":
            table = grid(content, cfg["table"], cfg["reader"], warn)
            return (label + "\n\n" if label else "") + table
        if key not in enabled:
            warn(f"{key} 未启用，标签与正文按原顺序保留")
            mode = "plain"
        else:
            parent = next(k for k in ancestors(modules, key) if cfg[k] != "inherit")
            mode = cfg[parent]
            if mode == "template" and not label and key in style.get("labels", {}):
                # A suppressed label must not leave a bare heading or separator.
                return content
            if mode == "template":
                return re.sub(r"{{(label|body)}}", lambda m: label if m[1] == "label" else content,
                              templates[parent]).strip()
        if mode == "alert" and cfg["reader"] != "enhanced":
            mode = "quote"
            warn("当前模式将提示框改为普通引用")
        if mode in ("quote", "alert") and any(s in content for s in ("$$", "| ---", "> [!", "<table", "```mermaid")):
            mode = "bold"
            warn("含块公式、表格或嵌套提示的引用改用粗体标签")
        head = {"plain": label, "heading": "#" * cfg["level"] + " " + label}.get(mode, "**" + label + "**")
        block = (head + "\n\n" if label else "") + content
        if mode in ("quote", "alert"):
            prefix = "> [!NOTE]\n" if mode == "alert" else ""
            return prefix + "\n".join("> " + line if line else ">" for line in block.splitlines())
        return block.rstrip()

    return wrap, inks, colored_math, warn


def render(source, style):
    warnings = []
    modules = catalog(style)
    wrap, inks, _, _ = formatters(style, warnings)
    stack = [("", "", [])]
    visible = hwlib.mask_code(source, preserve_offsets=True)
    display = False
    for n, (raw, line) in enumerate(zip(source.split("\n"), visible.split("\n")), 1):
        start, end = BLOCK.fullmatch(line), END.fullmatch(line)
        if start:
            key = start[1]
            if key != "table" and key not in modules:
                raise ValueError(f"第 {n} 行未定义模块 {key}")
            if stack[-1][0] == "table" or line != raw or "<!--" in (start[2] or "") or "-->" in (start[2] or ""):
                raise ValueError(f"第 {n} 行表格内不能再嵌套模块，标签仅用原稿文字")
            stack.append((key, resolve_label(style, key, start[2] or ""), []))
        elif end:
            if stack[-1][0] != end[1]:
                raise ValueError(f"第 {n} 行闭合不匹配 {end[1]}")
            key, label, lines = stack.pop()
            text = "\n".join(lines)
            # Stripping spaces here destroys blank fields such as the first header.
            content = text.strip("\n") if key == "table" else text.strip()
            stack[-1][2].append(wrap(key, label, content))
        else:
            if "<!-- wtm:" in line or "<!-- /wtm:" in line:
                raise ValueError(f"第 {n} 行模块标记须单独成行")
            if any(token in line for token in ("<!-- ink:", "<!-- /ink", r"\wtmInk")):
                raw = inks(raw, line, n, display)
            if len(re.findall(r"(?<!\\)\$\$", line)) % 2:
                display = not display
            stack[-1][2].append(raw)
    if len(stack) > 1:
        raise ValueError("未闭合模块 " + stack[-1][0])
    return "\n".join(stack[0][2]), warnings
