#!/usr/bin/env python3
"""Small end-to-end smoke tests for writing-to-md.

Run with the same interpreter used for the skill:

    <skill>/.venv/bin/python <skill>/tests/smoke.py

The fixtures are synthetic; no user notes are used.
"""
from __future__ import annotations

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

        print(f"ok: {CHECKS} smoke checks passed")


if __name__ == "__main__":
    main()
