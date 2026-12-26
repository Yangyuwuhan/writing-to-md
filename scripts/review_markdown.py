"""Small, offline reading aid for the Markdown produced by document.Page."""
from html import escape
import re

from html_tables import PALETTE, SPAN_RE
from hwlib import scan_code
from table_sources import pipe_cells


INLINE = re.compile(
    r"`(?P<code>[^`]+)`|(?P<math>\$(?:\\.|[^$\\])+\$)"
    r"|!\[(?P<image>[^\]]*)\]\([^)]+\)"
    r"|\*\*(?P<bold>.+?)\*\*"
    r"|" + SPAN_RE.pattern + r"(?P<ink>[^<]*)</span>"
)


def _inline(text, depth=0):
    """Only emit our own tags. Never copy attributes or follow input links."""
    if depth >= 3:
        return escape(text)
    parts, pos = [], 0
    for match in INLINE.finditer(text):
        parts.append(escape(text[pos:match.start()]))
        pos = match.end()
        if match["code"]:
            parts.append(f'<code>{escape(match["code"])}</code>')
        elif match["image"] is not None:
            parts.append(f'〔{escape(match["image"] or "插图")}〕')
        elif match["bold"]:
            parts.append(f'<strong>{_inline(match["bold"], depth+1)}</strong>')
        elif match["ink"] is not None and (color := SPAN_RE.match(match[0])[1].upper()) in PALETTE:
            parts.append(f'<span style="color:#{color}">{_inline(match["ink"], depth+1)}</span>')
        else:
            parts.append(escape(match[0]))
    return "".join(parts) + escape(text[pos:])


def _row(line, tag):
    offsets = pipe_cells(line) or [(0, len(line))]
    cells = (_inline(line[a:b].strip()) for a, b in offsets)
    return "<tr>" + "".join(f"<{tag}>{cell}</{tag}>" for cell in cells) + "</tr>"


def render(text: str) -> str:
    """Render basic structure. Keep TeX, diagrams and complex HTML as source."""
    lines = text.splitlines()
    _, fences = scan_code(lines)
    ends = {start: end if end is not None else len(lines)-1 for start, _, end in fences}
    parts = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if i in ends:
            source = "\n".join(lines[i:ends[i]+1])
            parts.append(f"<pre><code>{escape(source)}</code></pre>")
            i = ends[i] + 1
            continue
        if line.startswith(("$$", "<table>")):
            end = "$$" if line.startswith("$$") else "</table>"
            start = i
            rest = line[2:]
            while end not in rest and i + 1 < len(lines):
                i += 1
                rest = lines[i]
            source = "\n".join(lines[start:i+1])
            parts.append(f"<pre>{escape(source)}</pre>")
        elif (heading := re.fullmatch(r"(#{1,6})\s+(.+)", line)):
            level = len(heading[1])
            parts.append(f"<h{level}>{_inline(heading[2])}</h{level}>")
        elif line.startswith(">"):
            quote = []
            while i < len(lines) and lines[i].startswith(">") and i not in ends:
                quote.append(_inline(lines[i][1:].lstrip()))
                i += 1
            parts.append("<blockquote>" + "<br>".join(quote) + "</blockquote>")
            continue
        elif ("|" in line and i+1 < len(lines) and "|" in lines[i+1]
              and re.fullmatch(r"[| :\-]+", lines[i+1]) and "---" in lines[i+1]):
            parts.append("<table><thead>" + _row(line, "th") + "</thead><tbody>")
            i += 2
            while i < len(lines) and "|" in lines[i] and i not in ends:
                parts.append(_row(lines[i], "td"))
                i += 1
            parts.append("</tbody></table>")
            continue
        elif line.strip():
            parts.append(f"<p>{_inline(line)}</p>")
        i += 1
    return "\n".join(parts)
