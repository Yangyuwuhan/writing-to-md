"""Keep shared guide links, module list and Agent recipe executable."""
import json
from pathlib import Path
import re
import tempfile
import sys

from smoke_support import SKILL, run


def check_handbook():
    sys.path.insert(0, str(SKILL / "scripts"))
    import document
    import rulebook as rb
    source = (SKILL / "references/handbook.md").read_text(encoding="utf8")
    for scene in rb.SCENES:
        rule = rb.preset(scene)
        opt = rule["options"]
        expected = [scene, str(len(rule["enabled"])), "通用＋"+rb.SCENES[scene],
                    {"basic":"通用","math":"数学","enhanced":"增强"}[opt["reader"]],
                    {"block":"默认着色","none":"不保留颜色标记","full":"公式单独着色"}[opt["color"]],
                    {"auto":"自动","linear":"按行展开"}[opt["table"]],str(opt["level"]),str(opt["font"])]
        assert "| " + " | ".join(expected) + " |" in source, scene
    covered = set()
    for section in re.split(r"(?m)^(?=##+ )", source):
        scene = next((s for s in rb.SCENES if section.startswith("### "+s+"模块")), "学术")
        rule = rb.preset(scene)
        for raw in re.findall(r"\x60{3}json\n(.*?)\n\x60{3}", section, re.S):
            data = document.parse(raw)
            if isinstance(data, list):
                result = document.Page(data,rule)
                keys = set(result.counts).intersection(rb.CATALOG)
                assert keys <= set(rule["enabled"])
                covered.update(keys)
                assert result.markdown
            elif "labels" in data:
                rule.update(data)
                out = document.Page([{"solution":"甲"},{"proof":"乙","label":"原证"},{"summary":"丙"}], rb.profile(rule))
                assert out.markdown == "**解答**\n\n甲\n\n**证明**\n\n乙\n\n丙"
            else:
                rule = rb.preset("办公")
                rule.update(data)
                rule["enabled"].append("risk")
                rule["options"]["risk"] = "template"
                assert document.Page([{"risk":"交期可能延后。","label":"风险"}], rb.profile(rule)).markdown == "**风险** · 交期可能延后。"
    assert covered == set(rb.CATALOG), set(rb.CATALOG)-covered


def main():
    check_handbook()
    docs = [SKILL / "SKILL.md", SKILL / "README.md", *(SKILL / "references").rglob("*.md")]
    for doc in docs:
        source = doc.read_text(encoding="utf8")
        source = re.sub(r"(?ms)^([~\x60]{3}).*?^\1\s*$", "", source)
        for target in re.findall(r"\]\(([^)]+)\)", source):
            if "://" in target:
                continue
            relative, _, anchor = target.partition("#")
            path = doc.parent / relative if relative else doc
            assert path.exists(), (doc, target)
            if anchor:
                headings = re.findall(r"(?m)^#+ (.+)$", path.read_text(encoding="utf8"))
                slugs = [re.sub(r"[^\w -]", "", s.lower()).replace(" ", "-") for s in headings]
                assert anchor in slugs, (doc, target, slugs)

    modules = (SKILL / "references/modules.md").read_text(encoding="utf8")
    catalog = json.loads((SKILL / "assets/modules.json").read_bytes())
    for key in catalog:
        assert chr(96) + key + chr(96) in modules, key
    guide = (SKILL / "references/styles.md").read_text(encoding="utf8")
    recipe = re.search(r"\x60{3}json\n(.*?)\n\x60{3}", guide, re.S)[1]
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        patch, weekly, team = (root / n for n in ("patch.json", "weekly.json", "team.json"))
        patch.write_text(recipe, encoding="utf8")
        run("rules.py", "save", "--preset", "办公", "--name", "周会", "--enable", "excerpt",
            "--set", "decision=quote", "--set", "level=3", "--out", weekly)
        run("rules.py", "save", "--style", weekly, "--patch", patch, "--enable", "risk",
            "--set", "risk=template", "--out", team)
        result = run("rules.py", "preview", "--style", team, "--module", "risk")
        assert result.stdout.strip() == "**风险**\n\n交期可能延后。"
    print(f"ok: {len(docs)} guides, module IDs, Agent recipe")


if __name__ == "__main__":
    main()
