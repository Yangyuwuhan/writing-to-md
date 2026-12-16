"""Exercise the agent CLI with temporary synthetic scans."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "flow.py"


def run(cwd: Path, *args: str | Path, body: str = "", code: int = 0):
    result = subprocess.run(
        [sys.executable, "-B", str(SCRIPT), *map(str, args)],
        cwd=cwd,
        input=body,
        capture_output=True,
        encoding="utf-8",
    )
    assert result.returncode == code, (args, result.stdout, result.stderr)
    return result


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="w2md-flow-") as temp:
        root = Path(temp).resolve()
        scans = root / "示例扫描"
        scans.mkdir()
        image = Image.new("RGB", (1200, 1600), "white")
        image.save(scans / "scan-2.png")
        ImageDraw.Draw(image).rectangle((150, 200, 850, 650), fill="black")
        image.save(scans / "scan-1.png")
        project = root / "两页样例"
        style = root / "方案.json"
        style.write_text('{"version": 3}', encoding="utf-8")
        run(root, "start", "--input", scans, "--work", project, "--style", style, code=2)
        assert not project.exists()
        style.write_text('{"modules":{"tip":"提示"},"options":{"tip":"heading"}}', encoding="utf-8")
        start = run(root, "start", "--input", scans, "--work", project, "--style", style, "--format", "md")
        opened = json.loads(start.stdout)
        assert Path(opened["project"]) == project
        assert opened["near_blank_pages"] == [2] and "near-blank" in start.stderr
        assert [Path(item["image"]).name for item in opened["page_list"]] == ["page-001.png", "page-002.png"]
        assert json.loads((project / "style.json").read_text(encoding="utf-8"))["options"]["tip"] == "heading"
        auto = json.loads(run(root, "start", "--input", scans).stdout)
        assert Path(auto["project"]) == root / "示例扫描 (1)"
        assert auto["rule"] == "学术" and (Path(auto["project"]) / "style.json").is_file()

        def progress():
            return json.loads(run(root, "status", "--work", project).stdout)

        status = progress()
        assert status["expected"] == status["pending"] == [1, 2] and status["completed"] == []
        assert not status["ready"]
        page_one = ("page", "--work", project, "--page", "1")
        run(root, "page", "--work", project, "--page", "9", code=2)
        run(root, *page_one, "--confidence", "nan", body="无效置信度", code=2)
        run(root, *page_one, body="<!-- page:2 -->\n\n错页", code=2)
        run(root, *page_one, body="文字后置锚点\n<!-- page:1 -->", code=2)
        run(root, *page_one, body="<!-- page:abc -->", code=2)
        run(root, *page_one, body="<!-- wtm:tip -->\n模块未关闭", code=2)
        fragment = project / "transcripts" / "page-001.md"
        assert not fragment.exists()
        source = root / "源稿.md"
        source.write_text("<!-- page:1 -->\n\n<!-- wtm:tip 示例 -->\n合成内容。\n<!-- /wtm:tip -->\n", encoding="utf-8-sig")
        saved = json.loads(run(root, *page_one, "--file", source, "--confidence", "0.6").stdout)
        assert Path(saved["transcript"]) == fragment and saved["confidence"] == 0.6
        original = fragment.read_bytes()
        assert original.startswith(b"<!-- page:1 -->\n\n") and b"\r" not in original
        run(root, *page_one, body="禁止覆盖", code=2)
        run(root, *page_one, "--force", body="<!-- page:2 -->", code=2)
        assert fragment.read_bytes() == original
        assert progress()["completed"] == [1]
        sidecar = fragment.with_suffix(".json")
        previous = sidecar.read_text(encoding="utf-8")
        for invalid in ("{bad", '{"page":2}', '{"page":1,"confidence":2}', '{"extra":NaN}'):
            sidecar.write_text(invalid, encoding="utf-8")
            status = progress()
            assert status["pending"] == [1, 2] and any(
                item["code"] == "invalid-fragment" and item["page"] == 1 for item in status["issues"]
            )
        sidecar.write_text(previous, encoding="utf-8")
        fragment.write_text("<!-- page:1 -->\n<!-- wtm:tip 错误 -->", encoding="utf-8")
        assert progress()["completed"] == []
        fragment.write_bytes(original)
        alias = fragment.with_name("page-0001.md")
        alias.write_bytes(original)
        assert any(item["code"] == "duplicate-fragment" for item in progress()["issues"])
        alias.unlink()

        first_finish = run(root, "finish", "--work", project, code=2)
        assert "missing-fragment" in first_finish.stderr
        blank = project / "transcripts" / "page-002.md"
        blank_meta = blank.with_suffix(".json")
        blank_meta.write_text('{"page":2}', encoding="utf-8")
        run(root, "page", "--work", project, "--page", "2", code=2)
        assert not blank.exists() and blank_meta.read_text(encoding="utf-8") == '{"page":2}'
        run(root, "page", "--work", project, "--page", "2", "--force")
        assert blank.read_bytes() == b"<!-- page:2 -->\n"
        assert progress()["ready"]

        run(root, *page_one, "--force", body="::: invalid\n")
        failed = run(root, "finish", "--work", project, code=2)
        assert "mdcheck failed" in failed.stderr
        assert (project / "draft" / "note.md").is_file() and not (project / "final").exists()
        run(root, *page_one, "--force", "--file", source, "--confidence", "0.6")
        result = json.loads(run(root, "finish", "--work", project, "--title", "合成笔记", "--force").stdout)
        assert result["released"] and result["pages"] == 2
        final = project / "final"
        note = (final / "note.md").read_text(encoding="utf-8")
        assert "#### 示例" in note and note.endswith("<!-- page:2 -->\n")
        manifest = json.loads((final / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["title"] == "合成笔记" and manifest["fragments"][0]["confidence"] == 0.6
        assert "low-confidence" in (final / "review.md").read_text(encoding="utf-8")
        run(root, "finish", "--work", project, code=2)
        assert (final / "note.md").read_text(encoding="utf-8") == note
        # Reformat the same source across a rule change, without a recognition pass.
        config = project / "style.json"
        rule = json.loads(config.read_bytes())
        rule["options"]["tip"] = "bold"
        config.write_text(json.dumps(rule), encoding="utf8")
        run(root, "finish", "--work", project, "--force")
        assert (final / "note.md").read_text(encoding="utf8") == note.replace("#### 示例", "**示例**")
        assert fragment.read_bytes() == original
        missing = run(root, "status", "--work", root / "不存在", code=2)
        assert json.loads(missing.stdout)["issues"][0]["code"] == "invalid-project"
    print("ok: flow CLI")


if __name__ == "__main__":
    main()
