"""Validate the restricted HTML table syntax used in transcriptions."""
from __future__ import annotations

import re
from html.parser import HTMLParser

PALETTE = {"C00000", "1F6FEB", "2E7D32", "E65100", "6A1B9A", "6B6B6B"}
SPAN_RE = re.compile(r'<span\s+style="color:\s*#([0-9A-Fa-f]{6})\s*">')
TABLE_BLOCK_RE = re.compile(r"^ {0,3}<table\b[^>]*>.*?</table\s*>[ \t]*$", re.I | re.M | re.S)
PAGE_MARKER_RE = re.compile(r"^\s*<!--\s*page:\s*\d+\s*-->\s*$", re.M)


CELLS = {"td", "th"}
PARENTS = {
    "table": {None},
    "thead": {"table"},
    "tbody": {"table"},
    "tr": {"table", "thead", "tbody"},
    "td": {"tr"},
    "th": {"tr"},
    "br": CELLS | {"span"},
    "span": CELLS,
}
SPAN_LIMITS = {"colspan": 1000, "rowspan": 65534}


class TableError(ValueError):
    """The table violates the supported HTML subset."""


class TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []
        self.width: int | None = None
        self.row = 0
        self.column = 0
        self.occupied: list[tuple[int, int, int]] = []
        self.row_style: str | None = None
        self.had_head = False
        self.had_body = False
        self.group_start = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        parent = self.stack[-1] if self.stack else None
        if tag not in PARENTS or parent not in PARENTS[tag]:
            raise TableError(f"<{tag}> is not allowed here")
        if tag == "span":
            match = SPAN_RE.fullmatch(self.get_starttag_text() or "")
            if not match or match[1].upper() not in PALETTE:
                raise TableError("invalid color span in table cell")
        elif tag in CELLS:
            self.add_cell(attrs)
        elif attrs:
            raise TableError(f"<{tag}> does not accept attributes")

        if tag in {"thead", "tbody"}:
            if self.row_style == "direct":
                raise TableError("use either direct rows or row groups")
            self.row_style = "groups"
            if tag == "thead" and (self.had_head or self.had_body):
                raise TableError("<thead> must appear once at most, before <tbody>")
            self.had_head |= tag == "thead"
            self.had_body |= tag == "tbody"
            self.group_start = self.row
        elif tag == "tr":
            if parent == "table":
                if self.row_style == "groups":
                    raise TableError("use either direct rows or row groups")
                self.row_style = "direct"
            self.row += 1
            self.column = 0
            self.occupied = [span for span in self.occupied if span[2] >= self.row]

        if tag != "br":
            self.stack.append(tag)

    def add_cell(self, attrs: list[tuple[str, str | None]]) -> None:
        spans: dict[str, int] = {}
        for name, value in attrs:
            if name not in SPAN_LIMITS or name in spans:
                raise TableError(f"unsupported or duplicate cell attribute: {name}")
            if value is None or not re.fullmatch(r"[0-9]{1,5}", value):
                raise TableError(f"{name} must be a positive integer")
            limit = SPAN_LIMITS[name]
            if not 1 <= int(value) <= limit:
                raise TableError(f"{name} must be between 1 and {limit}")
            spans[name] = int(value)

        start = self.column
        for left, right, _ in sorted(self.occupied):
            if left <= start < right:
                start = right
        end = start + spans.get("colspan", 1)
        if any(start < right and left < end for left, right, _ in self.occupied):
            raise TableError(f"row {self.row}: cell overlaps an earlier rowspan")
        self.occupied.append((start, end, self.row + spans.get("rowspan", 1) - 1))
        self.column = end

    def handle_endtag(self, tag: str) -> None:
        if not self.stack or self.stack[-1] != tag:
            raise TableError(f"unexpected </{tag}>")
        self.stack.pop()
        if tag == "tr":
            self.check_row()
        if tag in {"thead", "tbody", "table"}:
            first = self.group_start if tag != "table" else 0
            if self.row == first:
                raise TableError(f"<{tag}> has no rows")
            if any(last > self.row for _, _, last in self.occupied):
                raise TableError(f"rowspan extends past the end of <{tag}>")

    def check_row(self) -> None:
        width = 0
        for start, end, _ in sorted(self.occupied):
            if start != width:
                raise TableError(f"row {self.row}: gap between cells")
            width = end
        if not width:
            raise TableError(f"row {self.row}: no cells")
        if self.width is None:
            self.width = width
        elif width != self.width:
            raise TableError(f"row {self.row}: {width} columns, expected {self.width}")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "br":
            raise TableError(f"<{tag}/> needs an explicit closing tag")
        self.handle_starttag(tag, attrs)

    def handle_data(self, data: str) -> None:
        if data.strip() and (not self.stack or self.stack[-1] not in CELLS | {"span"}):
            raise TableError("table text must be inside a cell")

    def handle_decl(self, decl: str) -> None:
        raise TableError("HTML declarations are not allowed in a table")

    handle_pi = handle_decl
    unknown_decl = handle_decl


def check_tables(body: str, source_lines: list[str], errors: list[dict]) -> list[str]:
    """Check standalone tables and blank their lines for ordinary Markdown checks."""
    outside = body.split("\n")
    for match in TABLE_BLOCK_RE.finditer(body):
        first = body.count("\n", 0, match.start())
        last = first + match[0].count("\n") + 1
        source = "\n".join(source_lines[first:last])
        parser = TableParser()
        try:
            if PAGE_MARKER_RE.search(source):
                raise TableError("close the table before the next page anchor")
            if re.search(r"\n[ \t]*\n", source):
                raise TableError("omit blank lines inside the HTML table")
            parser.feed(source)
            parser.close()
            if parser.stack or parser.width is None:
                raise TableError("table is incomplete")
        except (TableError, AssertionError) as exc:
            line = first + parser.getpos()[0]
            errors.append({"code": "html-table", "message": f"line {line}: {exc}"})
        outside[first:last] = [""] * (last - first)
    return outside
