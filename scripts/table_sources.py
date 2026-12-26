"""Short table sources shared by the JSON renderer and release checks."""
import re
from html_tables import check_tables

FLOW = re.compile(r"(?:flowchart|graph)\s+(?:LR|RL|TD|TB|BT)\b", re.I)
ARRAY = re.compile(r"\\begin\{array\}\{([clr| ]+)\}(.+?)\\end\{array\}", re.S)
# Match whole code spans, formulas and escapes before looking for cell dividers.
PIPE_TOKEN = re.compile(r"(?P<code>`+).*?(?P=code)|(?P<math>\$\$?)(?:\\.|[^$\\\n])+(?P=math)|\\.|\|")


def flowchart(source):
    if not FLOW.match(source) or not re.search(r"(?:-->|---|==>|-\.->|~~~|--o|--x)", source):
        raise ValueError("流程图请写 flowchart TD 或 graph LR，保留节点、箭头和分支")
    if re.search(r"(?im)(?:^\s*|;\s*)(?:click|style|classDef|linkStyle|callback|href)\b|%%\{|(?i:https?:|javascript:|data:)|<\s*/?[a-z!]|`|@\{", source):
        raise ValueError("流程图只接受静态流程，不接受链接、脚本、HTML、配置或样式")
    if any(source.count(a) != source.count(b) for a,b in [("[","]"),("(",")"),("{","}")]):
        raise ValueError("流程图节点括号不匹配")
    return source


def validate_html(text):
    errors = []
    if (not re.fullmatch(r"<table>.*</table>", text, re.I | re.S)
            or len(re.findall(r"<table\b", text, re.I)) != 1
            or re.search(r"<!--|<!|<\?|!\[|`", text)):
        raise ValueError("每个 table 仅可提交一张完整 HTML 表")
    rest = check_tables(text, text.splitlines(), errors)
    if errors or any(line.strip() for line in rest):
        raise ValueError(errors[0]["message"] if errors else "表格外有额外内容")
    return text


def pipe_cells(line):
    """Cell offsets for both source validation and the final Markdown check."""
    bars = [m.start() for m in PIPE_TOKEN.finditer(line) if m[0] == "|"]
    if not bars:
        return []
    cuts = [-1, *bars, len(line)]
    cells = [(a+1, b) for a,b in zip(cuts, cuts[1:])]
    if not line[:bars[0]].strip():
        cells = cells[1:]
    if not line[bars[-1]+1:].strip():
        cells = cells[:-1]
    return cells


def portable_token(match):
    """GFM splits raw pipes even inside formulas and inline code."""
    token = match[0]
    if match["code"]:
        return re.sub(r"\\.|\|", lambda m: r"\|" if m[0] == "|" else m[0], token)
    if not match["math"] or "|" not in token:
        return token
    if re.search(r"\\begin\{array\}\{[^}]*\|", token):
        raise ValueError("带竖线的 array 请单独提交为数学表格")

    def bar(m):
        if m[0].startswith(r"\text"):
            return m[0].replace("|", r"\textbar{}")
        if m[0] not in ("|", r"\|"):
            return m[0]
        # TeX \| is a double bar. Leave a delimiter before a following letter.
        command = r"\vert" if m[0] == "|" else r"\Vert"
        return command + (" " if token[m.end()].isalpha() else "")

    return re.sub(r"\\text(?:rm|it|bf|sf|tt|normal)?\{[^{}]*\}|\\.|\|", bar, token)


def pipe_table(source, render):
    """Validate source cells and substitute only their non-padding text."""
    lines = source.split("\n")
    if len(lines) < 2:
        raise ValueError("管道表需包含表头和分隔行")
    output = []
    for i, line in enumerate(lines):
        cells = pipe_cells(line)
        if not cells:
            raise ValueError("每行用 | 分格，或提交 flowchart、array、HTML 表格及裁图坐标")
        if i == 0:
            width = len(cells)
        if not width or len(cells) != width:
            raise ValueError(f"第 {i+1} 行与首行列数不符，缺失格请保留分隔符")
        if i == 1:
            if not all(re.fullmatch(r":?-{3,}:?", line[a:b].strip()) for a,b in cells):
                raise ValueError("管道表第二行须为完整分隔行，每列至少三个短横")
        else:
            parts = []
            start = 0
            for a,b in cells:
                cell = line[a:b].strip()
                if cell:
                    offset = line.index(cell, a, b)
                    parts.extend((line[start:offset], PIPE_TOKEN.sub(portable_token, render(cell))))
                    start = offset + len(cell)
            line = "".join(parts) + line[start:]
        output.append(line)
    return "\n".join(output)


def array_source(text):
    if text.startswith("$$") and text.endswith("$$"):
        text = text[2:-2].strip()
    match = ARRAY.fullmatch(text)
    if not match or "$" in text or re.search(r"\\(?:begin|end)\b", match[2]):
        raise ValueError("分布律请用单个 array 环境，列格式用 c、l、r 和 |")
    width = len(re.findall("[clr]", match[1]))
    rows = [r.strip() for r in re.split(r"\\\\", match[2].replace(r"\hline", "")) if r.strip()]
    if not width or len(rows) < 2 or any(len(re.split(r"(?<!\\)&", r)) != width for r in rows):
        raise ValueError("array 至少两行，列格式和各行列数必须一致")
    return text
