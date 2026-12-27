"""Page format 3 JSON contract tested without loading rule files."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import document


class TestPage(unittest.TestCase):
    def setUp(self):
        modules = [dict(id=k, type=k if k != "question" else "content",
                        label=dict(mode="source", value=""), layout="plain", template="")
                   for k in ("heading", "text", "image", "table", "question")]
        self.profile = dict(version=3, color="default", modules=modules)
        self.question = modules[-1]

    def md(self, *blocks):
        return document.Page(list(blocks), self.profile).markdown

    def invalid(self, *blocks):
        for block in blocks:
            with self.subTest(block=block), self.assertRaises(ValueError):
                self.md(block)

    def test_json(self):
        for raw in ('[{"text":"a","text":"b"}]', '[NaN]', '[Infinity]', '[', '{}', '"a"'):
            with self.assertRaises(ValueError):
                document.preview(raw, self.profile)
        self.assertEqual(document.preview('[]', self.profile), ("", []))
        saved = dict(version=3, page=1, confidence=None, blocks=[])
        self.assertEqual(document.validate_saved(saved, 1, "page"), saved)
        for bad in (dict(version=1), dict(page=True), dict(confidence=2), dict(blocks={})):
            with self.assertRaises(ValueError):
                document.validate_saved(saved | bad, 1, "page")

    def test_blocks(self):
        self.assertEqual(self.md("a", {"text": "b"}, {"heading": "c"}, {"heading": "d", "level": 4}),
                         "a\n\nb\n\n## c\n\n#### d")
        self.invalid("", {}, [], True, {"text": "x", "level": 3}, {"heading": "x", "level": 5},
                     {"heading": "a\nb"}, {"text": "x", "question": "x"}, {"question": []},
                     {"question": [1]}, {"text": ["x"]}, {"text": {"text": "x", "ink": "red"}},
                     {"math": "1"}, {"figure": [0,0,1,1]}, {"text": "x", "old": "y"},
                     "<!-- wtm:question -->", "<!-- 存疑: x -->", r"\wtmInk{blue}{y}")
        self.profile["modules"].pop(1)
        self.invalid("x", {"question": ["x"]}, {"text": "x"})
        self.assertEqual(self.md({"question": "x"}), "x")

    def test_doubt(self):
        page = document.Page([{"question": ["?", {"text": "a **?**", "doubt": "位置"},
                                             {"text": "", "doubt": "整段不清"}]}], self.profile, page=4)
        self.assertEqual(page.questions, [
            dict(page=4, path="blocks[0].question[1]", kind="doubt", text="位置"),
            dict(page=4, path="blocks[0].question[2]", kind="doubt", text="整段不清")])
        self.assertEqual(page.markdown, "?\n\na **?**")
        self.invalid({"text": "x", "doubt": ""}, {"text": "x", "doubt": True}, {"text": ""})

    def test_continuation(self):
        for mode in ("default", "fixed", "hidden"):
            self.question["label"] = dict(mode=mode, value="题")
            first = dict(continuation=True, question=["承接上页", "第二行"])
            page = document.Page([first], self.profile, page=1)
            self.assertTrue(page.continuation)
            self.assertEqual(page.markdown, "承接上页\n\n第二行")
            self.assertEqual(self.md(dict(first, label="续")), "续\n\n承接上页\n\n第二行")
        self.question["label"]["mode"] = "default"
        self.assertEqual(self.md(dict(text="本页余文", continuation=True), {"question": "新题"}),
                         "本页余文\n\n题\n\n新题")
        self.assertFalse(document.Page([], self.profile).continuation)
        self.invalid(*(dict(text="x", continuation=value) for value in (False, 1, "true", None)),
                     dict(question=[first]), dict(heading="题", continuation=True),
                     dict(image=[0,0,1,1], continuation=True), dict(table=[1,1,3,3], continuation=True))
        with self.assertRaises(ValueError):
            self.md("本页第一段", first)

    def test_doubt_box(self):
        box = [0, 120, 1000, 200]
        item = dict(doubt_box=box, text="", doubt="字迹模糊")
        page = document.Page([{"question": ["下文", item]}], self.profile, page=5)
        self.assertEqual(page.questions, [dict(page=5, kind="doubt", path="blocks[0].question[1]",
                                               text="字迹模糊", box=box)])
        self.assertEqual(page.markdown, "下文")
        self.assertFalse(page.boxes)
        self.assertFalse(page.figure_boxes)
        self.invalid(dict(text="x", doubt_box=box),
                     *(dict(item, doubt_box=v) for v in (
                         None, "位置", [0,0,2], [True,0,2,3], [0,0,1.5,3], [1,1,1,3],
                         [1,1,2,1], [0,2,1,1], [-1,0,2,3], [0,0,1001,3])))

    def test_layout(self):
        q = dict(question="a\nb", label="题")
        for mode, expected in [("plain", "题\n\na\nb"), ("bold", "**题**\n\na\nb"),
                               ("heading", "#### 题\n\na\nb"), ("quote", "> **题**\n>\n> a\n> b"),
                               ("alert", "> [!NOTE]\n> **题**\n>\n> a\n> b"),
                               ("template", "### 题\na\nb")]:
            self.question.update(layout=mode, template="### {{label}}\n{{body}}")
            self.assertEqual(self.md(q), expected)
        self.question.update(label=dict(mode="default", value="默认"))
        self.assertEqual(self.md(dict(question="a")), "### 默认\na")
        self.assertEqual(self.md(q), "### 题\na\nb")
        self.question["label"]["mode"] = "fixed"
        self.assertEqual(self.md(q), "### 默认\na\nb")
        self.assertEqual(self.md(q | dict(label="")), "a\nb")
        self.question["label"]["mode"] = "hidden"
        self.assertEqual(self.md(q), "a\nb")

    def test_math(self):
        source = "第 1 段 $a+b$。\n\n$$\n" + r"\begin{aligned}x&=1\\" + "\n" + r"y&=2\end{aligned}" + "\n$$"
        self.assertEqual(self.md(source), source)
        source = r"价格 \$1，$a+\$b$，$x\\$"
        self.assertEqual(self.md(source), source)
        self.invalid("$a", "$$a$", "$a$$", "$$x$$$", "$a\nb$", "$ $", "$x}$", "$$x{y$$",
                     "$\frac{1}{2}$", "$a\neq b$", "$\times x$")
        code = "\x60$x 【【bad:y】】\x60"
        self.assertEqual(self.md(code), code)

    def test_ink(self):
        self.assertEqual(self.md("【red:a】"), "【red:a】")
        self.assertEqual(self.md("【【red:甲$x$乙】】"),
                         '<span style="color:#C00000">甲</span>' + r"$\textcolor{#C00000}{x}$" +
                         '<span style="color:#C00000">乙</span>')
        self.assertEqual(self.md("$$(a+b)^2=a^2+【【red:2ab】】+b^2$$"),
                         r"$$(a+b)^2=a^2+\textcolor{#C00000}{2ab}+b^2$$")
        self.assertEqual(self.md(dict(question=["a", dict(text="b", ink="default"), "【【default:c】】"], ink="blue")),
                         '<span style="color:#1F6FEB">a</span>\n\nb\n\nc')
        self.assertEqual(self.md(dict(text=r"$\frac{【【red:x】】}{y}$", ink="blue")),
                         r"$\textcolor{#1F6FEB}{\frac{\textcolor{#C00000}{x}}{y}}$")
        self.assertEqual(self.md(dict(text="$a+【【default:b】】$", ink="red")), r"$\textcolor{#C00000}{a+}b$")
        self.invalid("【【red:a", "【【red:】】", "【【red:【【blue:x】】】】", "【【unknown:x】】",
                     "【【red:$x】】$", "$a【【red:x$】】", {"text": "abc", "ink": "unknown"})
        self.profile["color"] = "markers"
        self.assertEqual(self.md("【【red:$x$】】", dict(text="a", ink="green")), "【【red:$x$】】\n\n【【green:a】】")
        self.profile["color"] = "none"
        self.assertEqual(self.md(dict(text="【【red:$x$】】", ink="blue")), "$x$")

    def test_adjacent_formula_and_grouped_reset(self):
        original = r"$S=b^2$【【red:$=(a+c)r$】】"
        self.assertEqual(self.md(original), r"$S=b^2 \textcolor{#C00000}{=(a+c)r}$")
        self.assertEqual(self.md(dict(text=r"$\frac{【【default:x】】}{y}$", ink="blue")),
                         r"$\textcolor{#1F6FEB}{\frac{\textcolor{#000000}{x}}{y}}$")
        self.profile["color"] = "none"
        self.assertEqual(self.md(original), r"$S=b^2 =(a+c)r$")
        self.profile["color"] = "markers"
        self.assertEqual(self.md(original), original)

    def test_pipe(self):
        for table in ("| a | b |\n|:---|----:|\n| - |   |", "a|b\n---|---\nx|a\\|b",
                      "a|b\n---|---\n**?**|-"):
            self.assertEqual(self.md(dict(table=table)), table)
        self.invalid(*(dict(table=value) for value in ("a|b\nx|y", "a|b\n---|---\nx|y|z",
                     "a|b\n--|---", "a|b\n---|---\nx", [["a"], ["b"]], {}, [])))

    def test_pipe_math(self):
        head = "a|b\n---|---\n"
        for source, expected in [
            (r"$|x|$|a\|b", r"$\vert x\vert$|a\|b"),
            (r"$\left|x\right|$|$\|u\|$", r"$\left\vert x\right\vert$|$\Vert u\Vert$"),
            (r"$P(A|B)$|$\text{a|b}$", r"$P(A\vert B)$|$\text{a\textbar{}b}$"),
            (r"`a|b`|`c\|d`", r"`a\|b`|`c\|d`"),
            (r"【【red:$|x|$】】|1", r"$\textcolor{#C00000}{\vert x\vert}$|1"),
            (r"\$1|x\\", r"\$1|x\\"),
        ]:
            with self.subTest(source=source):
                self.assertEqual(self.md(dict(table=head + source)), head + expected)
        self.invalid(dict(table=head + "$|x|$|a|b"))

    def test_other_tables(self):
        array = r"\begin{array}{c|c}a&b\\\hline 0&1\end{array}"
        self.assertEqual(self.md(dict(table=array)), "$$\n" + array + "\n$$")
        self.assertIn(r"\textcolor{#C00000}{1}", self.md(dict(table=array.replace("1", "【【red:1】】"))))
        html = '<table><tr><td colspan="2">**?**<br>甲</td></tr><tr><td>1</td><td>2</td></tr></table>'
        self.assertEqual(self.md(dict(table=html)), html)
        flow = "flowchart TD\nA --> B"
        fence = "\x60\x60\x60mermaid\n" + flow + "\n\x60\x60\x60"
        self.assertEqual(self.md(dict(table=flow)), fence)
        self.assertEqual(self.md(dict(table=fence)), fence)
        self.invalid(*(dict(table=x) for x in (array.replace("a&b","a"), html.replace("甲","<script>"),
                     html.replace("colspan","onclick"), flow+"\nclick A foo", flow+"; style B fill:red")))

    def test_crop(self):
        box = [0,50,200,900]
        page = document.Page([dict(image=box), dict(table=box)], self.profile, 7)
        self.assertEqual(page.figure_boxes, {tuple(box)})
        self.assertEqual(list(page.crop_refs.values()), [[box, box]])
        self.assertEqual(page.markdown.count("figures/p007-01.png"), 2)
        self.invalid(dict(image="file"), dict(image=[True,2,3,4]), dict(table=[0,0,3,1001]))


if __name__ == "__main__":
    unittest.main()
