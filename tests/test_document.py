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

    def test_review(self):
        for kind in ("array", "mermaid", "html", "pipe", "image", "linear"):
            info = json.loads(run("rules.py", "schema", "--table-kind", kind).stdout)
            self.assertEqual(list(info), ["table"])
            self.assertTrue(document.Page([info["table"]["example"]], self.rule).markdown)
        with self.assertRaisesRegex(ValueError, "table"):
            document.Page(["|甲|乙|\n|---|---|\n|1|2|"], self.rule)
        with self.assertRaisesRegex(ValueError, "solution"):
            document.Page([{"solution":"一\n二"}], self.rule)
        page = document.Page([{"question":"如图，求证。"}, "【各项公式待核】"], self.rule)
        self.assertTrue(any("裁图" in w for w in page.warnings))
        self.assertTrue(any("doubt" in w for w in page.warnings))
        table = document.Page([{"table":[["$X$","$0$"],["$P$","$1$"]]}], self.rule)
        self.assertIn(r"\begin{array}{c|c}", table.markdown)
        tex = r"\begin{array}{c|cc}X&0&1\\\hline P&1/2&1/2\end{array}"
        self.assertEqual(document.Page([{"table": "$"+tex+"$"}], self.rule).markdown,
                         document.Page([{"table": tex}], self.rule).markdown)
        with self.assertRaises(ValueError):
            document.Page([{"table":"$"+tex+"$ other"}], self.rule)
        self.assertTrue(document.Page([{"table":[10,10,990,990]}], self.rule).warnings)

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
        self.assertIn(r"\textcolor{#1F6FEB}{b}", outputs["彩笔"])
        self.assertEqual(outputs["学术"], outputs["彩笔"])  # standalone math shares the palette
        self.assertEqual(json.dumps(data), before)

    def test_block_ink(self):
        body = r"$a=b$；$b=c$，故 $a=c$。"
        data = [{"proof":body, "ink":"red", "label":""}]
        out = document.Page(data, self.rule).markdown
        self.assertEqual(out, '<span style="color:#C00000">' + body + '</span>')
        self.assertEqual(document.Page(["【red:"+body+"】"], self.rule).markdown, out)
        self.assertEqual(document.Page(data, rulebook.preset("简洁")).markdown, body)
        self.assertIn(out, document.Page([{"table":[["列"],[{"text":body,"ink":"red"}]]}],self.rule).markdown)
        formula = document.Page([{"math":"x+y","ink":"red"}], self.rule)
        self.assertEqual(formula.markdown, "$$\n\\textcolor{#C00000}{x+y}\n$$")

    def test_optional_fields(self):
        data = [{"solution": "甲"}, {"solution": "乙", "label": "法二"}, {"solution":"丙","label":""}]
        before = json.dumps(data)
        for mode, expected in (("source", ["法二"]), ("default", ["作答", "法二"]),
                               ("fixed", ["作答", "作答"]), ("hidden", [])):
            rule = rulebook.profile({"labels":{"solution":{"mode":mode, "value":"作答"}}})
            out = document.Page(data, rule).markdown
            self.assertEqual(re.findall(r"\*\*(.*?)\*\*", out), expected)
            self.assertEqual(json.dumps(data), before)
        self.assertEqual(document.Page(data[:1], self.rule).markdown, "**解**\n\n甲")
        old = {k:v for k,v in self.rule.items() if k != "labels"}
        self.assertEqual(document.Page(data[:1], rulebook.profile(old)).markdown, "甲")
        self.assertNotIn("question", guide(self.rule)["defaults"])
        self.assertNotIn("label", guide(self.rule, ["solution"])["solution"]["example"])
        self.assertEqual(guide(self.rule)["defaults"]["proof"], "证")
        self.assertNotIn("solution", guide(rulebook.preset("办公"))["defaults"])
        self.assertEqual(len(rulebook.DEFAULT_LABELS), 17)
        self.assertIn("default", schema(self.rule)["$defs"]["block"]["oneOf"][1]["properties"]["ink"]["enum"])
        rule = rulebook.profile({"options":{"headingLevel":3}})
        self.assertEqual(document.Page([{"heading":"甲"},{"heading":"乙","level":4}], rule).markdown, "### 甲\n\n#### 乙")
        for invalid in [{"value":""},{"mode":"typo"},{"mode":"fixed","value":"<b>"}]:
            with self.assertRaises(ValueError):
                rulebook.profile({"labels":{"proof":invalid}})

    def test_default_ink(self):
        blocks = [{"solution":[{"text":"正文","ink":"default"}, "前【default:中 $x$】后",
                  {"math":"y","ink":"default"}, {"table":[["顶"],[{"text":"原色","ink":"default"}]]}],
                  "ink":"red", "label":""}]
        for name in ("学术","彩笔","简洁"):
            out = document.Page(blocks, rulebook.preset(name)).markdown
            self.assertTrue(out.startswith("正文\n\n"))
            self.assertIn("中 $x$",out)
            self.assertIn("$$\ny\n$$",out)
            self.assertNotIn("原色</span>",out)
            self.assertNotIn("default",out)
            if name != "简洁":
                self.assertIn('>前</span>中 $x$<span',out)
                self.assertIn('>后</span>',out)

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
        self.assertIn(r"\textcolor{#2E7D32}{2}", full)
        self.assertIn(r"\textcolor{#C00000}{y}", full)
        self.assertIn('1F6FEB">中</span>', full)
        self.assertIn('6A1B9A">后', full)
        self.assertIn("前中后 $x+2$与 $y$", document.Page(blocks, rulebook.preset("简洁")).markdown)
        code = "`【red:字面】`"
        self.assertEqual(document.Page([code], self.rule).markdown, code)
        for text in ["【pink:x】","【red:】","【red:x","【blue:【red:x】】","【red:$x】$","$x【red:+y$】", "$【red:{x】}$"]:
            with self.assertRaisesRegex(ValueError, r"blocks\[0\]"):
                document.Page([text], self.rule)

    def test_table_sources(self):
        def render(mode, data, **opt):
            style = rulebook.profile({"options":{"table":mode, **opt}})
            return document.Page([{"table":data}],style)
        for mode in rulebook.CHOICES["table"]:
            style = rulebook.profile({"options":{"table":mode}})
            sample = guide(style,["table"])["table"]["example"]
            self.assertTrue(document.Page([sample],style).markdown)
        self.assertIn("| 甲 | - |",render("pipe","类别|值\n甲|").markdown)
        self.assertIn("| - | 甲 |",render("pipe","| |甲|\n|---|---|\n|X|1|").markdown)
        self.assertIn(r"$P(A|B)$",render("pipe","甲|乙\n条件|$P(A|B)$").markdown)
        self.assertNotIn("grid",rulebook.CHOICES["table"])
        self.assertEqual(rulebook.profile({"options":{"table":"grid"}})["options"]["table"],"array")
        short = render("array","X|0\nP|1").markdown
        self.assertIn(r"\begin{array}{c|c}", short)
        self.assertEqual(short.count(r"\hline"),1)
        self.assertEqual(short, render("array","$X$|$0$\n$P$|$1$").markdown)
        src = "flowchart LR\nA[甲] --> B[乙]"
        self.assertEqual(render("auto",src).markdown,"```mermaid\n"+src+"\n```")
        self.assertTrue(render("mermaid",[["甲"],["乙"]]).warnings)
        self.assertTrue(render("image",[10,20,950,990]).boxes)
        html = '<table><tr><td rowspan="2">甲</td><td>1</td></tr><tr><td>2</td></tr></table>'
        self.assertEqual(render("auto",html).markdown,html)
        for bad in ["flowchart LR\nA --> B\nclick B test","flowchart TD\nA --> B[",
                    html.replace('rowspan="2"','rowspan="3"'),html.replace("甲","<script>1</script>"),
                    "甲|乙\n1|2|3",r"\begin{array}{cc}X&1\\P\end{array}",[1,1,0,3]]:
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError,r"blocks\[0\].table"):
                render("auto",bad)

    def test_markers(self):
        rule = rulebook.profile({"options":{"color":"markers","reader":"basic"}})
        data = [{"text":"甲 $x$ 乙","ink":"red"}, {"math":"a+【green:b】"},
                {"table":"类别|值\n甲|【blue:蓝】"}]
        out = document.Page(data,rule).markdown
        self.assertIn("【red:甲 $x$ 乙】",out)
        self.assertIn("【green:b】",out)
        self.assertIn("【blue:蓝】",out)
        self.assertNotRegex(out,r"span|textcolor")
        self.assertEqual(guide(rule,["color"])["color"]["mode"],"markers")

    def test_tables(self):
        for scene in ("学术", "简洁", "彩笔"):
            row = ["取样", ["甲", {"text": "旁注", "ink": "red"}], "乙"]
            result = document.Page([{"table": [["", "A", "B"], row]}], rulebook.preset(scene))
            self.assertEqual(result.markdown.count("旁注"), 1)
            self.assertLess(result.markdown.index("甲"), result.markdown.index("旁注"))
            self.assertLess(result.markdown.index("旁注"), result.markdown.index("乙"))
        p = document.Page([{"table": [["", "类别"], ["^", "<"]]}], self.rule)
        self.assertIn("| - | 类别 |", p.markdown)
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
