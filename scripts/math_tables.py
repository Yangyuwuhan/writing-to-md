"""Table transcription and reader-specific fallbacks."""
import re
import hwlib


def cells_in(row):
    # Exclude code and math from separator detection without changing offsets.
    masked = hwlib.mask_code(row, preserve_offsets=True)
    masked = re.sub(r"(?<!\\)(\${1,2}).+?(?<!\\)\1", lambda m: "x" * len(m[0]), masked)
    start = 0
    for bar in re.finditer(r"(?<= )\|(?= )", masked):
        yield row[start:bar.start()].strip()
        start = bar.end()
    yield row[start:].strip()


def grid(text, mode, reader, warn):
    # Keep empty headers and trailing cells. Literal vertical bars in math use
    # \mid, \lvert, etc. Only a space-delimited bar separates cells.
    rows = [list(cells_in(row)) for row in text.splitlines()]
    if len(rows) < 2 or any(len(row) != len(rows[0]) for row in rows):
        raise ValueError("表格至少需要表头和一行数据，各行用 空格|空格 分隔相同数量的单元格")
    for i, row in enumerate(rows):
        for j, cell in enumerate(row):
            if cell == "^" and i > 1:
                row[j] = rows[i-1][j]
            elif cell == "<" and j:
                row[j] = row[j-1]
            elif cell in ("^", "<"):
                raise ValueError("合并单元格缺少参照")
    return format_rows(rows, mode, reader, warn)


def format_rows(rows, mode, reader, warn):
    """Render already separated cells, including literal < and ^ in JSON."""
    from table_sources import validate_html
    if mode == "html":
        from html import escape
        def render_cell(cell):
            return re.sub(r'<span style="color:#[A-F0-9]{6}">|</span>|[^<]+|<',
                          lambda m: m[0] if m[0].startswith(("<span ", "</span>")) else escape(m[0], quote=False), cell)
        lines = []
        for i,row in enumerate(rows):
            tag = "td" if i else "th"
            lines.append("<tr>" + "".join(f"<{tag}>{render_cell(c)}</{tag}>" for c in row) + "</tr>")
        return validate_html("<table>\n" + "\n".join(lines) + "\n</table>")
    if mode in ("mermaid", "image"):
        warn("已有行列数据缺少箭头或裁图坐标，保留数据并自动排版，未推断关系")
        mode = "auto"
    text = "\n".join(c for row in rows for c in row)
    cells = [c for row in rows for c in row]
    pure = all(re.fullmatch(r"\$[^$]+\$", c) for c in cells)
    long = any(len(c) > 44 or "$$" in c for c in cells)
    if mode == "auto":
        mode = "linear" if long else "array" if pure else "pipe"
    if reader == "basic" and "$" in text and mode != "linear":
        warn("通用模式将含公式的表格按行展开")
        mode = "linear"
    if mode == "array" and (not pure or any("&" in c or r"\begin" in c for c in cells)):
        warn("数学数组只接受全部为行内公式的单元格，混合表已展开")
        mode = "linear"
    if mode == "pipe" and ("$$" in text or any(re.search(r"(?<!\\)\|", c) for c in cells)):
        warn("单元格含块公式或竖线，已按行展开")
        mode = "linear"
    if mode == "array":
        # Only distribution rows have a dedicated label column.
        distribution = len(rows) == 2 and len(rows[0]) > 1 and rows[1][0] in ("$P$", "$p$", r"$\Pr$")
        columns = ("c|" + "c"*(len(rows[0])-1)) if distribution else "c"*len(rows[0])
        body = [" & ".join(c[1:-1] for c in r) for r in rows]
        body[0] += " " + r"\\ \hline"
        return "$$\n\\begin{array}{" + columns + "}\n" + body[0] + "\n" + " \\\\\n".join(body[1:]) + "\n\\end{array}\n$$"
    if mode == "pipe":
        if any(not c.strip() for row in rows for c in row):
            warn("管道表的空格已用 - 占位，原始空值保留在源稿")
            rows = [[c if c.strip() else "-" for c in row] for row in rows]
        rows = [rows[0], ["---"] * len(rows[0]), *rows[1:]]
        return "\n".join("| " + " | ".join(row) + " |" for row in rows)
    def field(key, cell):
        if cell.startswith("$$") and cell.endswith("$$"):
            return key + "\n\n$$\n" + cell[2:-2] + "\n$$"
        if len(cell) > 44 and re.fullmatch(r"\$[^$]+\$", cell):
            return key + "\n\n$$\n" + cell[1:-1] + "\n$$"
        if not key:
            return ("- " + cell).rstrip()
        return f"- {key} · {cell}".rstrip()
    return "\n\n---\n\n".join("\n\n".join(field(k, v) for k, v in zip(rows[0], row)) for row in rows[1:])
