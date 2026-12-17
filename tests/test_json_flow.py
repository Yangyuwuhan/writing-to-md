"""Exercise the primary JSON pipeline, including disk-only edits and re-render."""
from pathlib import Path
import json
from smoke_support import SKILL, run, fixture


def main():
    with fixture() as (root, scans):
        work = root / "项目"
        def flow(command, *args, expect=0):
            result = run("flow.py", command, "--work", work, *args, expect=expect)
            return json.loads(result.stdout) if not expect else result.stderr

        project = flow("start", "--input", scans)
        assert project["format"] == "json" and "meeting" not in project["schema"]["modules"]
        assert len(project["page_list"]) == 2
        file = root / "一页.json"
        file.write_text("[]", encoding="utf8")
        flow("page", "--page", "2", "--file", file)
        data = [{"question": "求 $x$。", "label": "例题"},
                {"solution": [{"math": r"x=\frac{1}{2}"}, "唯一的解"], "ink": "red"},
                {"table": [["", "甲"], ["$E(X)$", "$np$"]]},
                {"image": [10, 10, 600, 800], "old": "旧注", "doubt": "箭头"}]
        args = ("--page", "1", "--file", file)
        file.write_text(json.dumps(data), encoding="utf-8-sig")
        for flag in ("--figures", "--tables"):
            flow("page", *args, flag, "2", expect=2)
        posted = flow("page", *args, "--confidence", "0.65", "--figures", "1", "--tables", "1")
        stored = Path(posted["transcript"])
        assert stored.name == "page-001.doc.json"
        assert not stored.with_name("page-001.md").exists()
        snapshot = stored.read_bytes()
        assert json.loads(snapshot)["blocks"] == data
        assert posted["counts"]["image"] == 1
        assert any("draft/figures" in hint for hint in posted["review"])
        img = work / "draft/figures" / posted["figures"][0]
        assert img.is_file()
        flow("page", *args, expect=2)
        for value in ["正文", r'[{"math":"\theta"}]', '[{"image":[0,1,2]}]']:
            file.write_text(value, encoding="utf8")
            flow("page", *args, "--force", expect=2)
            assert stored.read_bytes() == snapshot
        alias = stored.with_name("page-001.md")
        alias.write_text("<!-- page:1 -->\nambiguous", encoding="utf8")
        assert not flow("status")["ready"]
        flow("finish", expect=2)
        alias.unlink()
        for key, bad in [("version", 2), ("page", 2), ("blocks", "text"), ("confidence", 2)]:
            stored.write_text(json.dumps({**json.loads(snapshot), key: bad}), encoding="utf8")
            assert flow("status")["pending"] == [1]
            run("assemble.py", "--work", work, expect=2)
        stored.write_bytes(snapshot)
        status = flow("status")
        assert status["ready"] and status["counts"]["1"]["question"] == 1
        img.unlink()
        assert flow("finish")["released"]
        assert img.exists() and (work / "final/figures" / img.name).exists()
        draft = json.loads((work / "draft/manifest.json").read_bytes())
        assert draft["fragments"][0]["file"].endswith(".doc.json")
        review = (work / "final/review.md").read_text(encoding="utf8")
        for word in ("箭头", "旧注", "low-confidence"):
            assert word in review
        original = (work / "final/note.md").read_text(encoding="utf8")
        assert original.count("<!-- page:") == 2 and "#### 例题" in original and "<span " in original
        assert ">解</span>" in original and "label" not in json.loads(snapshot)["blocks"][1]
        preview = run("rules.py", "preview", "--work", work, "--file", stored).stdout.strip()
        assert preview in original
        run("rules.py", "save", "--preset", "简洁", "--out", work/"style.json", "--force")
        flow("finish", "--force")
        simple = (work / "final/note.md").read_text(encoding="utf8")
        assert "#### 例题" not in simple and "<span " not in simple and "| ---" not in simple
        assert r"x=\frac{1}{2}" in simple and simple.count("唯一的解") == 1
        assert stored.read_bytes() == snapshot
        data = [{"table":"甲|乙\n1|"}, {"table":"flowchart LR\nA[开始] --> B[结束]"},
                {"table":r"\begin{array}{|c|c|}\hline X&0\\\hline P&1\\\hline\end{array}"},
                {"table":'<table><tr><th colspan="2">甲</th></tr><tr><td>1</td><td>2</td></tr></table>'},
                {"table":[120,130,650,720]}, {"text":"甲 $x$","ink":"red"}]
        run("rules.py","save","--preset","学术","--set","color=markers","--out",work/"style.json","--force")
        file.write_text(json.dumps(data),encoding="utf8")
        flow("page",*args,"--force")
        flow("finish","--force")
        final = (work/"final/note.md").read_text(encoding="utf8")
        for token in ("| 1 | - |","```mermaid", r"\hline", 'colspan="2"', "figures/", "【red:甲 $x$】"):
            assert token in final,token
    print("ok: JSON ingest, page validation, crops, replay and release")


if __name__ == "__main__":
    main()
