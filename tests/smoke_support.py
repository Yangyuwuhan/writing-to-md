"""Shared command runner and synthetic fixtures for the smoke tests."""
from __future__ import annotations

import json
import os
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


def scan_import(project_root: Path, scans: Path, name: str) -> Path:
    result = run(
        "ingest.py",
        "--input", str(scans),
        "--root", str(project_root),
        "--name", name,
    )
    data = json.loads(result.stdout)
    project = Path(data["project"])
    check(project.is_dir(), f"project not created: {project}")
    check((project / "work/project.json").is_file(), "project.json missing")
    return project


def ingest(project_root, scans, name):
    work = project_root / name
    run("flow.py", "start", "--input", scans, "--work", work)
    return work


def write_fragment(project, page, body, confidence=0.9):
    target = project / "work/incoming" / f"page-{page:03d}.json"
    target.write_text(json.dumps(body if isinstance(body, list) else [body]), encoding="utf-8")
    run("flow.py", "page", "--page", str(page), "--work", project, "--file", target,
        "--confidence", str(confidence))


def clean_fragments(project):
    write_fragment(project, 1, [
        {"heading":"课堂笔记"}, {"heading":"一、基本概念", "level":3},
        "正文与 $a^2+b^2=c^2$。", "$$\n\\frac{1}{2}\n$$", "红色重点 【【red:先看条件】】。",
        {"table":"| 项目 | 说明 |\n|---|---|\n| A | 示例 |"},
        "脚注[^1]\n\n[^1]: 说明文字。",
        "行内示例 " + chr(96) + "![](figures/not-a-real-file.png)" + chr(96)])
    write_fragment(project, 2, [{"heading":"例 1"}, {"image":[50,50,900,900]}])


def assemble_and_check(project: Path) -> None:
    run("assemble.py", "--work", str(project), "--title", "课堂笔记")
    run("mdcheck.py", "--work", str(project))
    report = json.loads((project / "work/.cache/checks" / "mdcheck.json").read_text(encoding="utf-8"))
    check(report["ok"], f"mdcheck errors: {report['errors']}")
    check(report["pages"] == 2, f"expected 2 pages, got {report['pages']}")
