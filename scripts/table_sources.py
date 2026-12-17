"""Short table sources shared by the JSON renderer and release checks."""
import re
import hwlib
from html_tables import check_tables

FLOW = re.compile(r"(?:flowchart|graph)\s+(?:LR|RL|TD|TB|BT)\b", re.I)
ARRAY = re.compile(r"\\begin\{array\}\{([clr| ]+)\}(.+?)\\end\{array\}", re.S)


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


def pipe_rows(source):
    rows = []
    for i, line in enumerate(source.splitlines()):
        line = line.strip()
        if not line:
            raise ValueError("管道表中不能有空行")
        visible = hwlib.mask_code(line, preserve_offsets=True)
        visible = re.sub(r"(?<!\\)\$[^$\n]+?\$", lambda m: "x"*len(m[0]), visible)
        bars = [m.start() for m in re.finditer(r"(?<!\\)\|", visible)]
        if not bars:
            raise ValueError("每行用 | 分格，或提交 flowchart、array、HTML 表格及裁图坐标")
        if i == 0:
            framed = bars[0] == 0 and bars[-1] == len(line)-1
        start = 1 if framed and bars[0] == 0 else 0
        end = len(line)-1 if framed and bars[-1] == len(line)-1 else len(line)
        cuts = [start-1, *(n for n in bars if start <= n < end), end]
        row = [line[a+1:b].strip() for a,b in zip(cuts,cuts[1:])]
        if rows and len(row) != len(rows[0]):
            raise ValueError(f"第 {i+1} 行与首行列数不符，缺失格请保留分隔符")
        if i == 1 and all(re.fullmatch(r":?-{3,}:?", c) for c in row):
            continue
        rows.append(row)
    return rows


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


def distribution(rows):
    def cell(s):
        if s.startswith("$") and s.endswith("$") and not s.startswith("$$"):
            s = s[1:-1]
        if re.search(r"(?<!\\)&|\$|\\(?:begin|end|hline)\b|\\\\|<span", s):
            raise ValueError("分布律每格只写单个数学表达式，复杂结构请直接提供 array 或原图")
        return s
    body = [" & ".join(cell(c) for c in row) for row in rows]
    return (r"\begin{array}{|" + "c|"*len(rows[0]) + "}\n\\hline\n"
            + "".join(line + r" \\ \hline" + "\n" for line in body) + r"\end{array}")
