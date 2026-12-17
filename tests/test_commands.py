"""Agent-driven customization via portable JSON and CLI."""
import json
from pathlib import Path
import tempfile
from smoke_support import run


def main():
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        patch, style = root / "patch.json", root / "style.json"
        old = root / "old.json"
        old.write_text('{"options":{"color":"text"}}', encoding="utf8")
        run("rules.py", "save", "--style", old, "--out", patch)
        assert json.loads(patch.read_bytes())["options"]["color"] == "block"
        assert json.loads(old.read_bytes())["options"]["color"] == "text"
        run("rules.py", "save", "--set", "color=text", "--out", style, expect=2)
        patch.write_text(json.dumps({
            "modules": {"risk": {"title": "风险", "parent": "note", "cue": "原文明确标注",
                                 "example": "<!-- wtm:risk 风险 -->\n延期\n<!-- /wtm:risk -->"}},
            "templates": {"risk": "**{{label}}** · {{body}}"},
            "overrides": {"decision": {"title": "决定"}},
        }), encoding="utf-8")
        run("rules.py", "save", "--preset", "办公", "--name", "周报", "--patch", patch,
            "--enable", "risk", "--set", "risk=template", "--set", "font=19", "--out", style)
        patch.write_text(json.dumps({"labels":{"risk":{"value":"风险点"}, "action":{"mode":"hidden"}}}), encoding="utf8")
        run("rules.py", "save", "--style", style, "--patch", patch, "--out", style, "--force")
        assert json.loads(style.read_bytes())["labels"]["risk"]["mode"] == "default"
        patch.write_text('[{"risk":"待核对"}]',encoding="utf8")
        assert run("rules.py", "preview", "--style", style, "--file", patch).stdout.strip() == "**风险点** · 待核对"
        original = style.read_bytes()
        assert json.loads(original)["options"]["font"] == 19
        for op in (["--remove", "note"], ["--disable", "annotation", "--enable", "risk"],
                   ["--set", "reader=typo"]):
            run("rules.py", "save", "--style", style, "--out", style, "--force", *op, expect=2)
        run("rules.py", "save", "--out", style, expect=2)
        assert style.read_bytes() == original
        guide = json.loads(run("rules.py", "guide", "--style", style).stdout)
        assert guide["modules"]["decision"][0] == "决定" and "risk" in guide["modules"]
        assert run("rules.py", "preview", "--style", style, "--module", "risk").stdout.strip() == "**风险** · 延期"
        run("rules.py", "save", "--style", style, "--out", style, "--disable", "note", "--force")
        assert "risk" not in json.loads(style.read_bytes())["enabled"]
        run("rules.py", "save", "--style", style, "--out", style, "--remove", "risk", "--force")
        assert "risk" not in style.read_text(encoding="utf8")
    print("ok: CLI composition, preview and removal")


if __name__ == "__main__":
    main()
