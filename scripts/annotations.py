"""Place arrow notes on unambiguous text or just outside a complete formula."""
import json
import re

from bundle import DEFINITION, FOOTNOTE, math_spans, visible_markdown


# Hide generated formatting, code and link syntax without shifting source offsets.
MARKUP = re.compile(r'</?span\b[^>]*>|【【\w+:|】】|!?\[[^\]\n]*\]\([^)\n]*\)|\[\^[^\]\n]*\]')
TEX = re.compile(r"\\[a-zA-Z]+|\\.|\d+|[^\s]")


def locate(markdown, target, plain):
    """Return (offset, display) for a unique match, or None to keep the note inline."""
    visible = visible_markdown(markdown)
    if DEFINITION.search(visible):
        return None
    spans = list(math_spans(visible))
    if target.startswith("$"):
        # Look in the same formula before color commands were generated. Never
        # attach to a command name, a color code or a different formula.
        clean = visible_markdown(plain)
        originals = list(math_spans(clean))
        if len(spans) != len(originals):
            return None
        needle = TEX.findall(target[1:-1])
        match = None
        for (a, b), (start, end) in zip(originals, spans):
            tokens = TEX.findall(clean[a:b].strip("$"))
            for i in range(len(tokens) - len(needle) + 1):
                if tokens[i:i+len(needle)] == needle:
                    if match is not None:
                        return None
                    match = end, visible.startswith("$$", start)
        return match

    masked = list(MARKUP.sub(lambda m: "\0" * len(m[0]), visible))
    for start, end in spans:
        masked[start:end] = "\0" * (end - start)
    text = "".join(masked)
    if target not in plain:
        return None
    start = text.find(target)
    if start < 0 or text.find(target, start + 1) >= 0:
        return None
    end = start + len(target)
    # A marker after **term** and its closing color span stays outside both.
    while True:
        if markdown.startswith(("</span>", "】】"), end):
            end += 7 if markdown.startswith("</span>", end) else 2
        elif markdown.startswith("**", end) and markdown[:end].count("**") % 2:
            end += 2
        else:
            return end, False


class Notes:
    def __init__(self, page, blocks):
        self.page = page
        self.blocks = blocks
        self.definitions = []
        self.number = 0

    def add(self, target, body):
        if not self.number:
            self.reserved = {m[1].lower() for m in FOOTNOTE.finditer(json.dumps(self.blocks, ensure_ascii=False))}
        self.number += 1
        while f"p{self.page}-a{self.number}" in self.reserved:
            self.number += 1
        marker = f"[^p{self.page}-a{self.number}]"
        # A display formula may have multiple notes. Repeat the pointed-at
        # subexpression in each definition, without changing its TeX source.
        if target.startswith("$"):
            body = target + "　" + body
        lines = body.strip().splitlines()
        continuation = "".join("\n    " + line if line else "\n" for line in lines[1:])
        self.definitions.append(f"{marker}: {lines[0]}{continuation}")
        return marker
