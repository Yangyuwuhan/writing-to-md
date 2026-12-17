"""Rule-scoped JSON, rendering and diagnostics. No runtime dependencies."""
import json
import re
import sys
import unittest
from pathlib import Path

from smoke_support import SKILL, run
sys.path.insert(0, str(SKILL / "scripts"))
import document
from page_schema import guide, schema
import rulebook


class Documents(unittest.TestCase):
    def setUp(self):
        self.rule = rulebook.preset("学术")

    def test_dynamic_contract(self):
        self.assertNotIn("meeting", guide(self.rule)["modules"])
        with self.assertRaises(ValueError):
            guide(self.rule, ["meeting"])
        one = schema(self.rule, ["question"])
        self.assertNotIn("table", json.dumps(one))
        self.assertEqual(len(one["$defs"]["block"]["oneOf"]), 2)
        brief = run("rules.py", "schema", "--preset", "办公").stdout
        self.assertNotIn("question", brief)
        self.assertIn("meeting", brief)
        self.assertLess(len(brief), len(run("rules.py", "guide", "--preset", "办公").stdout))
        for scene in rulebook.SCENES:
            style = rulebook.preset(scene)
            modules = guide(style)["modules"]
            for key in [*document.BASE, *modules]:
                example = guide(style, [key])[key]["example"]
                page = document.Page([example], style)
                self.assertTrue(page.markdown)
                self.assertIn(key, page.counts)
                self.assertIn(key, schema(style, [key])["$defs"]["block"]["oneOf"][1]["required"])

    def test_custom_and_overrides(self):
        rule = rulebook.profile(dict(modules={"risk": dict(title="风险", cue="仅原文", parent="note"),
                                             "math": "旧模块"}, enabled=["risk", "math"],
                                     overrides={"note": dict(cue="自定义提示")}))
        self.assertEqual(guide(rule)["cues"], {"risk": "仅原文", "note": "自定义提示"})
        self.assertEqual(document.Page([{"@math": "正文"}], rule).markdown, "> 正文")
        blocks = [{"risk": "逾期", "label": "风险"}]
        self.assertEqual(document.Page(blocks, rule).markdown, "> **风险**\n>\n> 逾期")
        rule["enabled"] = []
        p = document.Page(blocks, rule)
        self.assertEqual(p.markdown, "风险\n\n逾期")
        self.assertTrue(p.warnings)

    def test_render(self):
        data = [{"heading": "公式"}, {"question": ["求 $x$。", {"solution": [
                {"math": r"x=\frac{1}{2}"}, {"text": "取正根", "old": "负", "doubt": "符号"}],
                "label": "解", "ink": "red"}], "label": "1. 例"},
                {"text": ["前", {"text": "中", "ink": "blue"}, "后"]},
                {"math": ["a+", {"text": "b", "ink": "blue"}]}]
        before = json.dumps(data)
        outputs = {}
        for scene in ["学术", "简洁", "彩笔"]:
            p = document.Page(data, rulebook.preset(scene))
            out = p.markdown
            outputs[scene] = out
            self.assertEqual(out.count("取正根"), 1)
            self.assertIn("<!-- 原读法: 负 -->", out)
            self.assertIn("<!-- 存疑: 符号 -->", out)
            self.assertIn(r"x=\frac{1}{2}", out)
            self.assertEqual(p.counts["math"], 2)
            self.assertNotRegex(out, r"<span[^>]*>[^<]*\$")
        self.assertIn(r"#### 1\. 例", outputs["学术"])
        self.assertNotIn("<span", outputs["简洁"])
        self.assertIn(r"\textcolor{blue}{b}", outputs["彩笔"])
        self.assertEqual(len(set(outputs.values())), 3)
        self.assertEqual(json.dumps(data), before)

    def test_block_ink(self):
        body = r"$a=b$；$b=c$，故 $a=c$。"
        data = [{"proof":body, "ink":"red"}]
        out = document.Page(data, self.rule).markdown
        self.assertEqual(out, '<span style="color:#C00000">' + body + '</span>')
        self.assertEqual(document.Page(["【red:"+body+"】"], self.rule).markdown, out)
        self.assertEqual(document.Page(data, rulebook.preset("简洁")).markdown, body)
        self.assertIn(out, document.Page([{"table":[["列"],[{"text":body,"ink":"red"}]]}],self.rule).markdown)
        formula = document.Page([{"math":"x+y","ink":"red"}], self.rule)
        self.assertEqual(formula.markdown, "$$\n\\textcolor{#C00000}{x+y}\n$$")

    def test_local_ink(self):
        short = [r"当 $b\mid a$ 时，称 $b$ 是 $a$ 的一个【red:因数】。",
                 {"table": [["项目", "方法"], ["抽样", "有放回【red:旁注】"]]},
                 {"math": r"\frac{【blue:a】}{b}"}]
        long = [{"text": [r"当 $b\mid a$ 时，称 $b$ 是 $a$ 的一个", {"text":"因数","ink":"red"}, "。"]},
                {"table": [["项目", "方法"], ["抽样", ["有放回", {"text":"旁注","ink":"red"}]]]},
                {"math": [r"\frac{", {"text":"a","ink":"blue"}, "}{b}"]}]
        for scene in rulebook.SCENES:
            rule = rulebook.preset(scene)
            self.assertEqual(document.Page(short, rule).markdown, document.Page(long, rule).markdown)
        blocks = [{"note": "前【blue：中】后 $x+【green:2】$【red:与 $y$】", "ink":"purple"}]
        full = document.Page(blocks, rulebook.preset("彩笔")).markdown
        self.assertIn(r"\textcolor{green}{2}", full)
        self.assertIn(r"\textcolor{red}{y}", full)
        self.assertIn('1F6FEB">中</span>', full)
        self.assertIn('6A1B9A">后', full)
        self.assertIn("前中后 $x+2$与 $y$", document.Page(blocks, rulebook.preset("简洁")).markdown)
        code = "`【red:字面】`"
        self.assertEqual(document.Page([code], self.rule).markdown, code)
        for text in ["【pink:x】","【red:】","【red:x","【blue:【red:x】】","【red:$x】$","$x【red:+y$】", "$【red:{x】}$"]:
            with self.assertRaisesRegex(ValueError, r"blocks\[0\]"):
                document.Page([text], self.rule)

    def test_tables(self):
        for scene in ("学术", "简洁", "彩笔"):
            row = ["取样", ["甲", {"text": "旁注", "ink": "red"}], "乙"]
            result = document.Page([{"table": [["", "A", "B"], row]}], rulebook.preset(scene))
            self.assertEqual(result.markdown.count("旁注"), 1)
            self.assertLess(result.markdown.index("甲"), result.markdown.index("旁注"))
            self.assertLess(result.markdown.index("旁注"), result.markdown.index("乙"))
        p = document.Page([{"table": [["", "类别"], ["^", "<"]]}], self.rule)
        self.assertIn("|  | 类别 |", p.markdown)
        self.assertIn("| ^ | < |", p.markdown)
        p = document.Page([{"table": [["$x$", "$P$"], ["$1$", r"$\frac12$"]]}], self.rule)
        self.assertIn(r"\begin{array}", p.markdown)
        p = document.Page([{"table": [["", "乙"], ["$P(A | B)$", {"text": "甲", "ink": "red"}]]}], self.rule)
        self.assertIn("$P(A | B)$", p.markdown)
        self.assertIn("甲</span>", p.markdown)
        self.assertNotIn("| ---", p.markdown)

    def test_reject(self):
        for raw in [r'[{"math":"\frac12"}]', r'[{"math":"\theta"}]', r'[{"math":"x\neq0"}]',
                    r'[{"math":"\begin{aligned}"}]', r'[{"math":"\sqrt{x}"}]',
                    r'[{"note":"a","note":"b"}]', '[NaN]', '{"blocks":[],"page":1,"version":true,"confidence":null}',
                    '{"blocks":[],"page":1,"version":1,"confidence":2}', '[{"text":"<!-- page:2 -->"}]',
                    '[{"table":[["甲","乙"],["丙"]]}]', '[{"image":[4,3,2,1]}]',
                    '[{"foo":"bar"}]', '[{"math":"x^{"}]', '[{"note":"a","bad":"b"}]',
                    '[{"text":"$$x$$"}]', '[{"text":"a","ink":"pink"}]', '["![x](fake.png)"]']:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                document.preview(raw, self.rule)
        with self.assertRaisesRegex(ValueError, re.escape("blocks[0].question[0].table[1]")):
            document.Page([{"question": [{"table": [["A"], ["B", "C"]]}]}], self.rule)
        self.assertEqual(document.Page([], self.rule).markdown, "")
        self.assertTrue(document.Page(["正文"], self.rule).warnings)


if __name__ == "__main__":
    unittest.main()
