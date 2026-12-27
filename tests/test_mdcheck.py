"""Markdown and HTML table validation"""
from __future__ import annotations

import json
import sys

from smoke_support import SKILL, assemble_and_check, check, check_delivery, fixture, ingest, run, write_fragment

sys.path.insert(0, str(SKILL / "scripts"))
from bundle import math_spans, visible_markdown


def check_footnotes() -> None:
    inline = r"$x+\$5+1$"
    display = "$$\n" + r"\begin{aligned}0 < x &< 1\\ x^2 &> 0\end{aligned}" + "\n$$"
    spans = rf"\$5 {inline} `$code$` <!-- $example$ --> {display} $$z\\$$"
    check([spans[a:b] for a, b in math_spans(visible_markdown(spans))] == [inline, display, r"$$z\\$$"],
          "math offsets changed near escaped dollars, comments, code or row breaks")
    with fixture() as (root, scans):
        work = ingest(root, scans, "脚注")
        draft = work / "work/.cache/draft/note.md"
        draft.parent.mkdir(parents=True, exist_ok=True)
        valid = (
            f"<!-- page:1 -->\n\n{inline}[^a]。{display}\n\n[^p1-a1]\n\n"
            r"\[^literal] `[^code]` <!-- [^ignored] -->" "\n\n"
            "~~~text\n$formula[^example]$\n[^a]: 样例\n~~~\n\n"
            "<!-- page:2 -->\n\n[^a]: 第一条[^p1-a1]。\n\n[^p1-a1]: $x^2$，易漏。\n"
        )
        draft.write_text(valid, encoding="utf-8", newline="\n")
        run("mdcheck.py", "--work", work)
        for old, new, code in [
            (inline + "[^a]", "$x[^a]+1$", "footnote-in-math"),
            (display, "$$\na^2[^p1-a1]+b=0\n$$", "footnote-in-math"),
            ("<!-- page:1 -->", "<!-- page:1 -->\n\n[^a]: 冲突", "footnote-duplicate"),
            ("[^a]: 第一条", "第一条", "footnote-missing"),
        ]:
            draft.write_text(valid.replace(old, new), encoding="utf-8", newline="\n")
            run("mdcheck.py", "--work", work, expect=1)
            report = json.loads((work / "work/.cache/checks/mdcheck.json").read_bytes())
            check({error["code"] for error in report["errors"]} == {code}, str(report))


def check_forbidden_syntax() -> None:
    with fixture() as (root, scans):
        forbidden = ingest(root, scans, "检查")
        invalid = """<!-- page:1 -->\n\n## 课堂笔记

脚注[^1]

[^1]: 说明。

```mermaid
graph TD; A-->B; click A "https://example.invalid"
```

\\begin{tikzpicture}
\\draw (0,0)--(1,1);
\\end{tikzpicture}

+---+---+
| a | b |
+---+---+

<span style="color:#C00000"><span style="color:#1F6FEB">x</span></span>

<style>body{color:red}</style>
<!-- page:2 -->\n\n## 第二页"""
        (forbidden / "work/.cache/draft").mkdir(parents=True, exist_ok=True)
        (forbidden / "work/.cache/draft/note.md").write_text(invalid, encoding="utf-8")
        result = run("mdcheck.py", "--work", str(forbidden), expect=1)
        report = json.loads((forbidden / "work/.cache/checks" / "mdcheck.json").read_text(encoding="utf-8"))
        codes = {error["code"] for error in report["errors"]}
        check({"mermaid", "tikz", "grid-table", "nested-span", "html-tag"} <= codes, f"missing forbidden codes: {codes}")


def check_pipe_release() -> None:
    with fixture() as (root, scans):
        work = ingest(root, scans / "scan-1.png", "公式表格")
        source = "a|b\n---|---\n$|x|$|a\\|b\n`a|b`|$P(A|B)$"
        page = work / "work/incoming/page-001.json"
        page.write_text(json.dumps([{"table":source}]), encoding="utf-8")
        run("flow.py", "batch", "--work", work, "--tables", "1=1")
        result = json.loads(run("flow.py", "finish", "--work", work).stdout)
        check(result["released"], "pipe table failed to release")
        note = check_delivery(work, result).read_text(encoding="utf-8")
        check(r"$\vert x\vert$|a\|b" in note and r"`a\|b`|$P(A\vert B)$" in note,
              "pipe table bars were lost or still split cells")

        draft = work / "work/.cache/draft/note.md"
        draft.parent.mkdir(parents=True, exist_ok=True)
        raw = "<!-- page:1 -->\n\n" + source + "\n"
        draft.write_text(raw, encoding="utf-8", newline="\n")
        run("mdcheck.py", "--work", work)
        draft.write_text(raw.replace("a\\|b", "a|b"), encoding="utf-8", newline="\n")
        run("mdcheck.py", "--work", work, expect=1)
        report = json.loads((work / "work/.cache/checks/mdcheck.json").read_text(encoding="utf-8"))
        check(any(e["code"] == "table-width" for e in report["errors"]), "missed extra column")


def check_html_tables() -> None:
    with fixture() as (root, scans):
        tables = ingest(root, scans, "合并表格")
        table = """<table>
  <thead>
    <tr><th rowspan="2">类别</th><th colspan="2">参数</th></tr>
    <tr><th>位置</th><th>尺度</th></tr>
  </thead>
  <tbody>
    <tr><td rowspan="2">正态分布</td><td>$x&lt;1$</td><td>条件<br />补充</td></tr>
    <tr><td colspan="2"><span style="color:#C00000">范围</span></td></tr>
  </tbody>
</table>"""
        write_fragment(tables, 1, {"table":table.replace('<span style="color:#C00000">范围</span>', "【【red:范围】】")})
        write_fragment(tables, 2, {"table":"<table><tr><td>无表头</td></tr></table>"})
        assemble_and_check(tables)
        result = json.loads(run("finalize.py", "--work", tables).stdout)
        check(table in check_delivery(tables, result).read_text(encoding="utf-8"), "HTML table changed on release")

        invalid_tables = {
            "overlap": '<table><tr><td>A</td><td rowspan="2">B</td></tr><tr><td colspan="2">C</td></tr></table>',
            "width": "<table><tr><td>A</td><td>B</td></tr><tr><td>C</td></tr></table>",
            "row-group": '<table><thead><tr><th rowspan="2">A</th></tr></thead><tbody><tr><td>B</td></tr></tbody></table>',
            "zero-span": '<table><tr><td colspan="0">A</td></tr></table>',
            "duplicate-attribute": '<table><tr><td colspan="1" colspan="2">A</td></tr></table>',
            "unsupported-attribute": '<table><tr><td style="color:red">A</td></tr></table>',
            "raw-html-in-code-span": "<table><tr><td>`<iframe></iframe>`</td></tr></table>",
            "invalid-nesting": "<table><tbody><td>A</td></tbody></table>",
            "cross-page": "<table><tr><td>A</td></tr>\n<!-- page:2 -->\n<tr><td>B</td></tr></table>",
        }
        for label, invalid in invalid_tables.items():
            (tables / "work/.cache/draft" / "note.md").write_text(
                f"<!-- page:1 -->\n\n{invalid}\n\n<!-- page:2 -->\n", encoding="utf-8", newline="\n"
            )
            run("mdcheck.py", "--work", str(tables), expect=1)
            report = json.loads((tables / "work/.cache/checks" / "mdcheck.json").read_text(encoding="utf-8"))
            check("html-table" in {item["code"] for item in report["errors"]}, f"missed invalid HTML table: {label}")


def main() -> None:
    with fixture() as (root, scans):
        work = ingest(root, scans, "不等式")
        write_fragment(work, 1, r"$0<p<1$，$x>0$，$0<a\leq1$，$\Delta>0$，$0<b<2$，$b>0$" + '\n\n条件 0<p<1。\n\n【【red:证明】】')
        write_fragment(work, 2, "$$\n0<p<1\n$$\n\n$x>0$")
        run("assemble.py", "--work", work, "--title", "不等式")
        run("mdcheck.py", "--work", work)
        with (work / "work/.cache/draft/note.md").open("a", encoding="utf8", newline="\n") as f:
            f.write('\n<p class="wrong">不允许</p>\n')
        run("mdcheck.py", "--work", work, expect=1)
    check_forbidden_syntax()
    check_footnotes()
    check_pipe_release()
    check_html_tables()
    print("ok: Markdown and HTML table validation")


if __name__ == "__main__":
    main()
