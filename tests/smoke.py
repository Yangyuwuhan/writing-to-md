#!/usr/bin/env python3
"""Small end-to-end smoke tests for writing-to-md.

Run with the same interpreter used for the skill:

    <skill>/.venv/bin/python <skill>/tests/smoke.py

The fixtures are synthetic; no user notes are used.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

SKILL = Path(__file__).resolve().parent.parent
PYTHON = sys.executable
CHECKS = 0


def run(script: str, *args: str, expect: int = 0) -> subprocess.CompletedProcess:
    result = subprocess.run(
        [PYTHON, "-B", str(SKILL / "scripts" / script), *args],
        capture_output=True,
        text=True,
    )
    if result.returncode != expect:
        raise AssertionError(
            f"{script} exited {result.returncode}, expected {expect}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def check(condition: bool, message: str) -> None:
    global CHECKS
    CHECKS += 1
    if not condition:
        raise AssertionError(message)


def make_scans(root: Path) -> Path:
    from PIL import Image, ImageDraw

    scans = root / "scans"
    scans.mkdir()
    for index, label in enumerate(("One", "Two"), 1):
        image = Image.new("RGB", (900, 1200), "white")
        draw = ImageDraw.Draw(image)
        draw.text((80, 100), label, fill="black")
        draw.line((80, 200, 800, 200), fill="black", width=3)
        image.save(scans / f"scan-{index}.png")
    return scans


def ingest(project_root: Path, scans: Path, name: str) -> Path:
    result = run(
        "ingest.py",
        "--input", str(scans),
        "--root", str(project_root),
        "--name", name,
    )
    data = json.loads(result.stdout)
    project = Path(data["project"])
    check(project.is_dir(), f"project not created: {project}")
    check((project / "project.json").is_file(), "project.json missing")
    return project


def write_fragment(project: Path, page: int, body: str, confidence: float = 0.9) -> None:
    (project / "transcripts").mkdir(exist_ok=True)
    (project / "transcripts" / f"page-{page:03d}.md").write_text(
        f"<!-- page:{page} -->\n\n{body.strip()}\n", encoding="utf-8"
    )
    (project / "transcripts" / f"page-{page:03d}.json").write_text(
        json.dumps({"page": page, "confidence": confidence}) + "\n", encoding="utf-8"
    )


def clean_fragments(project: Path, with_figure: bool = True) -> None:
    write_fragment(
        project,
        1,
        """## 课堂笔记

### 一、基本概念

正文与 $a^2+b^2=c^2$。

$$
\\frac{1}{2}
$$

红色重点 <span style="color:#C00000">先看条件</span>。

| 项目 | 说明 |
|---|---|
| A | 示例 |

脚注[^1]

[^1]: 说明文字。

行内示例：`![](figures/not-a-real-file.png)`、`> [!TIP]`。
""",
    )
    write_fragment(project, 2, "## 例 1\n\n![图 p2-1](figures/page-002-figure-1.png)" if with_figure else "## 例 1")
    if with_figure:
        (project / "draft" / "figures").mkdir(parents=True, exist_ok=True)
        shutil.copy2(SKILL / "assets" / "selftest.png", project / "draft" / "figures" / "page-002-figure-1.png")


def assemble_and_check(project: Path) -> None:
    run("assemble.py", "--work", str(project), "--title", "课堂笔记")
    run("mdcheck.py", "--work", str(project))
    report = json.loads((project / "checks" / "mdcheck.json").read_text(encoding="utf-8"))
    check(report["ok"], f"mdcheck errors: {report['errors']}")
    check(report["pages"] == 2, f"expected 2 pages, got {report['pages']}")


def check_repackaging(root: Path, scans: Path) -> None:
    from PIL import Image

    def package(*args: str, into: Path) -> list[Path]:
        result = run("package.py", *map(str, args), "--into", str(into))
        return [Path(path) for path in json.loads(result.stdout)["outputs"]]

    sources = []
    for number, color in enumerate(("black", "red"), 1):
        project = ingest(root, scans, f"源笔记{number}")
        write_fragment(project, 1, f"正文 {number}[^a]。\n\n![图](figures/shared.png)")
        write_fragment(project, 2, f"[^a]: 注释 {number}[^b]。\n    续行\n\n[^b]: 补充\n\n<!-- 存疑: 检查数字 -->")
        Image.new("RGB", (10, 10), color).save(project / "draft" / "figures" / "shared.png")
        assemble_and_check(project)
        run("finalize.py", "--work", str(project))
        sources.append(project / "final")

    check((sources[0] / "README.md").is_file(), "release entry missing")
    (sources[0] / "README.md").unlink()  # Legacy bundle fixture.
    library = root / "library"
    first, = package("archive", sources[0], into=library)
    second, = package("archive", sources[0], into=library)
    check(second.name == first.name + " (1)", "archive collision was not resolved")
    check(not (sources[0] / "README.md").exists(), "archiving modified the legacy bundle")
    check(first.joinpath("note.md").read_bytes() == sources[0].joinpath("note.md").read_bytes(),
          "archiving changed the transcript")
    moved = first.rename(root / "moved")
    (part, reordered) = package("split", moved, "--part", "1", "单页", "--part", "2,1", "换序", into=library)
    body = part.joinpath("note.md").read_text(encoding="utf-8")
    check("[^a]: 注释 1[^b]。" in body and "    续行" in body and "[^b]: 补充" in body,
          "split lost a cross-page or nested footnote definition")
    check("检查数字" not in part.joinpath("review.md").read_text(encoding="utf-8"),
          "split carried an unrelated review item")
    check("**p1** doubt" in reordered.joinpath("review.md").read_text(encoding="utf-8"),
          "split did not remap review page numbers")
    check(part.joinpath("figures/shared.png").is_file(), "image failed after moving source bundle")

    merged, = package("merge", part, sources[1], "--title", "合并", into=library)
    body = merged.joinpath("note.md").read_text(encoding="utf-8")
    check("正文 1[^source-1-a]" in body and "正文 2[^source-2-a]" in body, "footnote names collided")
    check(merged.joinpath("figures/source-1/shared.png").read_bytes()
          != merged.joinpath("figures/source-2/shared.png").read_bytes(), "same-name images were overwritten")
    meta = json.loads(merged.joinpath("manifest.json").read_text(encoding="utf-8"))
    check([record["origin"]["page"] for record in meta["fragments"]] == [1, 1, 2], "original pages were lost")
    check(meta["fragments"][0]["origin"]["md_sha256"]
          == json.loads(moved.joinpath("manifest.json").read_text(encoding="utf-8"))["md_sha256"],
          "nested reorganization did not preserve the original source")
    check([record["file"] for record in json.loads(part.joinpath("manifest.json").read_text(encoding="utf-8"))["original_inputs"]]
          == ["scan-1.png"], "split included unrelated input scans")

    entries = set(library.iterdir())
    for pages in ("9", "2-1", "1,1"):
        run("package.py", "split", str(moved), "--part", "1", "有效段", "--part", pages,
            "无效段", "--into", str(library), expect=2)
    check(set(library.iterdir()) == entries, "failed split left partial output")
    check(moved.joinpath("figures/shared.png").is_file(), "failed split modified source")
    broken = root / "broken"
    shutil.copytree(moved, broken)
    broken.joinpath("figures/shared.png").unlink()
    run("package.py", "archive", str(broken), "--into", str(library), expect=2)
    check(set(library.iterdir()) == entries, "missing figure left a partial archive")
    shutil.copy2(moved / "figures/shared.png", broken / "figures/shared.png")
    changed = broken / "note.md"
    changed.write_text(changed.read_text(encoding="utf-8").replace("[^b]: 补充", "无定义"),
                       encoding="utf-8", newline="\n")
    manifest = broken / "manifest.json"
    meta = json.loads(manifest.read_text(encoding="utf-8"))
    meta["md_sha256"] = hashlib.sha256(changed.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(meta), encoding="utf-8")
    failure = run("package.py", "merge", str(moved), str(broken), "--title", "失败",
                  "--into", str(library), expect=2)
    check("missing footnote definition" in failure.stderr, "undefined footnote was not diagnosed")
    check(set(library.iterdir()) == entries, "failed merge modified library")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="w2md-smoke-") as tmp_value:
        root = Path(tmp_value)
        scans = make_scans(root)

        project = ingest(root, scans, "课堂笔记")
        again = ingest(root, scans, "课堂笔记")
        check(again.name == "课堂笔记 (1)", f"collision suffix missing: {again}")
        check(
            (project / "pages" / "page-001.png").is_file()
            and (project / "pages" / "pages.json").is_file(),
            "page images or pages.json missing",
        )
        check(not (project / "pages" / "page-003.png").exists(), "unexpected extra page")

        clean_fragments(project)
        assemble_and_check(project)
        note = (project / "draft" / "note.md").read_text(encoding="utf-8")
        check(note.startswith("<!-- page:1 -->"), "note must start with page marker")
        check("脚注[^1]" in note, "footnote should be kept")
        check("`![](figures/not-a-real-file.png)`" in note, "inline code example should be kept")

        final = project / "final"
        run("finalize.py", "--work", str(project))
        check((final / "note.md").is_file(), "final note missing")
        check((final / "figures" / "page-002-figure-1.png").is_file(), "final figure missing")
        manifest = json.loads((final / "manifest.json").read_text(encoding="utf-8"))
        check(manifest["released"] is True, "clean final should be released")
        check(manifest["pages"] == 2, "final page count")

        run("cleanup.py", "--work", str(project))
        run("cleanup.py", "--work", str(project), "--apply")
        check((final / "note.md").is_file(), "cleanup removed final")
        check((project / "input" / "scan-1.png").is_file(), "cleanup removed input by default")
        check(not (project / "draft").exists(), "cleanup left draft")

        # Missing page must fail before writing a new draft.
        missing = ingest(root, scans, "缺页")
        write_fragment(missing, 1, "## 只有第一页")
        result = run("assemble.py", "--work", str(missing), expect=2)
        check("missing pages" in result.stderr, "missing-page error not reported")

        # A page marker after a heading must fail.
        marker = ingest(root, scans, "锚点位置")
        (marker / "transcripts" / "page-001.md").write_text(
            "## 标题在锚点前\n\n<!-- page:1 -->\n\n正文。\n", encoding="utf-8"
        )
        (marker / "transcripts" / "page-001.json").write_text('{"page": 1, "confidence": 0.9}\n', encoding="utf-8")
        write_fragment(marker, 2, "## 第二页")
        result = run("assemble.py", "--work", str(marker), expect=2)
        check("first line" in result.stderr, "marker-position error not reported")

        # mdcheck must reject forbidden syntax while allowing footnotes.
        forbidden = ingest(root, scans, "检查")
        write_fragment(
            forbidden,
            1,
            """## 课堂笔记

脚注[^1]

[^1]: 说明。

```mermaid
graph TD; A-->B
```

\\begin{tikzpicture}
\\draw (0,0)--(1,1);
\\end{tikzpicture}

+---+---+
| a | b |
+---+---+

<span style="color:#C00000"><span style="color:#1F6FEB">x</span></span>

<style>body{color:red}</style>
""",
        )
        write_fragment(forbidden, 2, "## 第二页")
        run("assemble.py", "--work", str(forbidden), "--title", "检查")
        result = run("mdcheck.py", "--work", str(forbidden), expect=1)
        report = json.loads((forbidden / "checks" / "mdcheck.json").read_text(encoding="utf-8"))
        codes = {error["code"] for error in report["errors"]}
        check({"mermaid", "tikz", "grid-table", "nested-span", "html-tag"} <= codes, f"missing forbidden codes: {codes}")

        # Merged cells must survive assemble, mdcheck and finalize.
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
        write_fragment(tables, 1, table)
        write_fragment(tables, 2, "<table><tr><td>无表头</td></tr></table>")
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

        # finalize must fail on mdcheck errors; --allow-errors writes released=false.
        gate = ingest(root, scans, "门禁")
        clean_fragments(gate)
        run("assemble.py", "--work", str(gate), "--title", "课堂笔记")
        (gate / "draft" / "note.md").write_text(
            (gate / "draft" / "note.md").read_text(encoding="utf-8") + "\n::: bad\n",
            encoding="utf-8",
        )
        run("finalize.py", "--work", str(gate), expect=2)
        check(not (gate / "final").exists(), "final created despite mdcheck failure")
        run("finalize.py", "--work", str(gate), "--allow-errors")
        gate_manifest = json.loads((gate / "final" / "manifest.json").read_text(encoding="utf-8"))
        check(gate_manifest["released"] is False, "allow-errors must write released=false")
        run("cleanup.py", "--work", str(gate), expect=2)

        check_repackaging(root, scans)

        print(f"ok: {CHECKS} smoke checks passed")


if __name__ == "__main__":
    main()
