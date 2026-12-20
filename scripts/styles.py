"""V3 module layout and inline text/TeX ink rendering."""
import re

import hwlib

INK = dict(red="C00000", blue="1F6FEB", green="2E7D32", orange="E65100", purple="6A1B9A", gray="6B6B6B")
TOKEN = re.compile(r"\\.|\$+|【【(?:([a-z]+)[:：])?|】】")
RAW = re.compile(r"<!--|<\s*/?(?:span|table|br|font|script|iframe|img|style)\b|!\[.*?\]\(|\\wtmInk\b", re.I)


def resolve_label(module, source):
    setting = module["label"]
    mode = setting["mode"]
    if source == "" or mode == "hidden":
        return ""
    if mode == "fixed" or (mode == "default" and source is None):
        return setting["value"]
    return source or ""


def wrap(module, label, body):
    mode = module["layout"]
    if mode == "template":
        template = module["template"]
        if not label and "{{label}}" in template:
            return body
        return re.sub(r"{{(label|body)}}", lambda m: label if m[1] == "label" else body, template).strip()
    if label:
        if mode == "heading":
            label = "#### " + label
        elif mode != "plain":
            label = "**" + label + "**"
        body = label + "\n\n" + body
    if mode in ("quote", "alert"):
        prefix = "> [!NOTE]\n" if mode == "alert" else ""
        body = prefix + "\n".join("> " + line if line else ">" for line in body.split("\n"))
    return body


def check_tex(tex):
    if not tex.strip():
        raise ValueError("公式内容不能为空")
    if re.search(r"\n(?:eq|abla|eg|ot|ewcommand|orm|atural)\b", tex):
        raise ValueError("疑似 LaTeX 被解析为换行，请双写反斜线")
    braces = 0
    for token in re.findall(r"\\.|[{}]", tex):
        braces += (token == "{") - (token == "}")
        if braces < 0:
            break
    if braces:
        raise ValueError("公式花括号不匹配")


def paint(value, color, mode, math):
    if not color or mode == "none" or not value.strip():
        return value
    if mode == "markers":
        return "【【" + color + ":" + value + "】】"
    if math:
        raw = value.strip()
        return value.replace(raw, r"\textcolor{#" + INK[color] + "}{" + raw + "}", 1)
    return re.sub(r"[^\n]+", lambda m: f'<span style="color:#{INK[color]}">{m[0]}</span>'
                  if m[0].strip() else m[0], value)


def join_inline(parts):
    """A5: adjacent inline math fragments can touch across a local ink marker."""
    output = []
    previous_math = False
    for plain, value in parts:
        if not value:
            continue
        if (previous_math and not plain and value.startswith("$") and not value.startswith("$$")):
            # A space in TeX is invisible but terminates a preceding control word.
            output[-1] = output[-1][:-1] + " " + value[1:]
        else:
            output.append(value)
        previous_math = not plain and value.endswith("$") and not value.endswith("$$")
    return "".join(output)


def render(value, ink, mode, *, math=False):
    """Tokenize once so a color can enclose a formula or sit wholly inside one."""
    visible = value if math else hwlib.mask_code(value, preserve_offsets=True)
    if RAW.search(visible):
        raise ValueError("勿嵌入 HTML、旧注释或图片路径")
    tokens = iter(TOKEN.finditer(visible))

    def section(start, closing, color, formula, local=False):
        parts = []
        resets = set()
        pos = start
        # Keep TeX arguments intact when a nested \textcolor overrides the
        # inherited color, e.g. \frac{【【red:x】】}{y}.
        def finish(end):
            raw = value[start:end]
            if closing and not raw.strip():
                raise ValueError("公式或局部笔色不能为空")
            if formula:
                check_tex(raw)
            if closing == "$" and "\n" in raw:
                raise ValueError("多行公式使用 $$...$$")
            whole = formula and color and not resets
            if formula and color and resets and mode == "default":
                # A reset inside a TeX group must not break \frac, scripts or braces.
                # Simple sibling terms can inherit the reader's unstyled foreground.
                depth = 0
                for index, (plain, part) in enumerate(parts):
                    if plain:
                        for brace in re.findall(r"\\.|[{}]", part):
                            depth += (brace == "{") - (brace == "}")
                    if index in resets and (depth or (index and re.search(r"[_^]$", parts[index-1][1]))):
                        whole = True
                        break
            rendered = []
            for i, (plain, part) in enumerate(parts):
                if i in resets and whole and mode == "default":
                    part = r"\textcolor{#000000}{" + part + "}"
                elif plain:
                    part = paint(part, None if whole else color, mode, formula)
                rendered.append((plain, part))
            result = join_inline(rendered)
            return paint(result, color, mode, True) if whole else result

        for token in tokens:
            symbol = token[0]
            if symbol.startswith("\\"):
                continue
            end = token.start()
            parts.append((True, value[pos:end]))
            pos = token.end()
            if symbol == closing:
                return finish(end), pos
            if symbol.startswith("$"):
                if formula or len(symbol) > 2:
                    raise ValueError("公式定界符不匹配，局部笔色不能跨出公式")
                inner, pos = section(pos, symbol, color, True, local)
                parts.append((False, symbol + inner + symbol))
            elif symbol.startswith("【【"):
                name = token[1]
                if local:
                    raise ValueError("局部笔色不可嵌套")
                if name not in (*INK, "default"):
                    raise ValueError("局部笔色需使用【【red:内容】】等已知颜色")
                inner, pos = section(pos, "】】", None if name == "default" else name, formula, True)
                if name == "default":
                    resets.add(len(parts))
                parts.append((False, value[end:pos] if mode == "markers" else inner))
            else:
                raise ValueError("局部笔色右括号多余或跨出公式")
        if closing:
            raise ValueError("未闭合的公式或局部笔色，缺少 " + closing)
        parts.append((True, value[pos:]))
        return finish(len(value)), len(value)

    result, _ = section(0, None, None if mode == "markers" else ink, math)
    return paint(result, ink, mode, math) if mode == "markers" else result
