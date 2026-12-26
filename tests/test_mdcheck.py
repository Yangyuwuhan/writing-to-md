"""Markdown and HTML table validation"""
from __future__ import annotations

import json

from smoke_support import assemble_and_check, check, fixture, ingest, run, write_fragment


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
        (forbidden / "draft/note.md").write_text(invalid, encoding="utf-8")
        result = run("mdcheck.py", "--work", str(forbidden), expect=1)
        report = json.loads((forbidden / "checks" / "mdcheck.json").read_text(encoding="utf-8"))
        codes = {error["code"] for error in report["errors"]}
        check({"mermaid", "tikz", "grid-table", "nested-span", "html-tag"} <= codes, f"missing forbidden codes: {codes}")


def check_pipe_release() -> None:
    with fixture() as (root, scans):
        work = ingest(root, scans / "scan-1.png", "公式表格")
        source = "a|b\n---|---\n$|x|$|a\\|b\n`a|b`|$P(A|B)$"
        page = work / "incoming/page-001.json"
        page.write_text(json.dumps([{"table":source}]), encoding="utf-8")
        run("flow.py", "batch", "--work", work, "--tables", "1=1")
        result = run("flow.py", "finish", "--work", work)
        check(json.loads(result.stdout)["released"], "pipe table failed to release")
        note = (work / "final/note.md").read_text(encoding="utf-8")
        check(r"$\vert x\vert$|a\|b" in note and r"`a\|b`|$P(A\vert B)$" in note,
              "pipe table bars were lost or still split cells")

        draft = work / "draft/note.md"
        raw = "<!-- page:1 -->\n\n" + source + "\n"
        draft.write_text(raw, encoding="utf-8", newline="\n")
        run("mdcheck.py", "--work", work)
        draft.write_text(raw.replace("a\\|b", "a|b"), encoding="utf-8", newline="\n")
        run("mdcheck.py", "--work", work, expect=1)
        report = json.loads((work / "checks/mdcheck.json").read_text(encoding="utf-8"))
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
        run("finalize.py", "--work", str(tables))
        check(table in (tables / "final" / "note.md").read_text(encoding="utf-8"), "HTML table changed on release")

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
            (tables / "draft" / "note.md").write_text(
                f"<!-- page:1 -->\n\n{invalid}\n\n<!-- page:2 -->\n", encoding="utf-8", newline="\n"
            )
            run("mdcheck.py", "--work", str(tables), expect=1)
            report = json.loads((tables / "checks" / "mdcheck.json").read_text(encoding="utf-8"))
            check("html-table" in {item["code"] for item in report["errors"]}, f"missed invalid HTML table: {label}")


def main() -> None:
    with fixture() as (root, scans):
        work = ingest(root, scans, "不等式")
        write_fragment(work, 1, r"$0<p<1$，$x>0$，$0<a\leq1$，$\Delta>0$，$0<b<2$，$b>0$" + '\n\n条件 0<p<1。\n\n【【red:证明】】')
        write_fragment(work, 2, "$$\n0<p<1\n$$\n\n$x>0$")
        run("assemble.py", "--work", work, "--title", "不等式")
        run("mdcheck.py", "--work", work)
        with (work / "draft/note.md").open("a", encoding="utf8", newline="\n") as f:
            f.write('\n<p class="wrong">不允许</p>\n')
        run("mdcheck.py", "--work", work, expect=1)
    check_forbidden_syntax()
    check_pipe_release()
    check_html_tables()
    print("ok: Markdown and HTML table validation")


if __name__ == "__main__":
    main()
