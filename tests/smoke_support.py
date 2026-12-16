"""Shared command runner and synthetic fixtures for the smoke tests."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent


@contextmanager
def fixture() -> Iterator[tuple[Path, Path]]:
    with tempfile.TemporaryDirectory(prefix="w2md-smoke-") as tmp:
        root = Path(tmp)
        yield root, make_scans(root)


def run(script: str, *args: str | Path, expect: int = 0) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [sys.executable, "-B", str(SKILL / "scripts" / script), *args],
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
    )
    if result.returncode != expect:
        raise AssertionError(
            f"{script} exited {result.returncode}, expected {expect}\n"
            f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
        )
    return result


def check(condition: bool, message: str) -> None:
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


def clean_fragments(project: Path) -> None:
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
    write_fragment(project, 2, "## 例 1\n\n![图 p2-1](figures/page-002-figure-1.png)")
    (project / "draft" / "figures").mkdir(parents=True, exist_ok=True)
    shutil.copy2(SKILL / "assets" / "selftest.png", project / "draft" / "figures" / "page-002-figure-1.png")


def assemble_and_check(project: Path) -> None:
    run("assemble.py", "--work", str(project), "--title", "课堂笔记")
    run("mdcheck.py", "--work", str(project))
    report = json.loads((project / "checks" / "mdcheck.json").read_text(encoding="utf-8"))
    check(report["ok"], f"mdcheck errors: {report['errors']}")
    check(report["pages"] == 2, f"expected 2 pages, got {report['pages']}")
