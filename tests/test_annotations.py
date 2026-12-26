"""Arrow transcription should never change TeX, source text or ordinary notes."""
from copy import deepcopy
import json
import sys
import unittest

from smoke_support import SKILL

sys.path.insert(0, str(SKILL / "scripts"))
from bundle import math_spans, visible_markdown
from document import Page
from rulebook import load_rule


def note(target, text="注意", **options):
    return dict(annotation=text, target=target, **options)


class Annotations(unittest.TestCase):
    def setUp(self):
        self.rule = load_rule("study", SKILL / "tests/notebooks")

    def page(self, *items):
        return Page(list(items), self.rule, page=2)

    def test_multiple_notes_on_unchanged_formula(self):
        formula = "$$\n" + r"\frac{4h+【【red:h^2】】}{h} = \text{结果}" + "\n$$"
        blocks = [formula, note("$4h$", "第一项"), note("$h^2$", "第二项", ink="red")]
        original = deepcopy(blocks)
        for mode in ("default", "none", "markers"):
            self.rule["color"] = mode
            result = self.page({"solution": blocks})
            raw = self.page({"solution": [formula]}).markdown
            self.assertTrue(result.markdown.startswith(raw + "\n\n[^p2-a1][^p2-a2]\n\n"))
            self.assertIn("[^p2-a1]: $4h$　第一项", result.markdown)
            self.assertIn("[^p2-a2]: $h^2$　", result.markdown)
            self.assertEqual(result.warnings, [])
        self.assertEqual(blocks, original)

    def test_targets_out_of_order_and_repeated(self):
        page = self.page("在**闭区间**取 $x=2$。", note("$x=2$"), note("闭区间"), note("闭区间"))
        self.assertTrue(page.markdown.startswith("在**闭区间**[^p2-a2][^p2-a3]取 $x=2$[^p2-a1]。"))
        self.assertNotIn("提示", page.markdown)

    def test_ordinary_unknown_and_ambiguous(self):
        plain = self.page({"annotation": "原文", "label": "", "doubt": "箭头方向不清"})
        self.assertEqual(plain.markdown, "> 原文")
        self.assertEqual(plain.questions[0]["text"], "箭头方向不清")
        for source, target in [
            ("甲和甲", "甲"), ("$x+x$", "$x$"), ("$x$ 和 $x$", "$x$"),
            (r"$\lim_{h\to0} 12$", "$i$"), ("$12$", "$2$"),
            ("$x^2$", "x"), ("没有这个词", "别处"), (chr(96)+"位置"+chr(96), "位置"),
            ({"solution": "正文"}, "解"), ({"image": [1, 2, 90, 100]}, "图"),
            ({"table": "a|b\n---|---\n1|2"}, "a"),
        ]:
            with self.subTest(source=source, target=target):
                page = self.page(source, note(target, "原话"))
                self.assertTrue(page.warnings)
                self.assertTrue(page.markdown.endswith("> 原话"))
                self.assertNotIn("[^p2-", page.markdown)
        self.assertTrue(self.page(note("孤立")).warnings)

    def test_reserved_ids_label_multiline_and_doubt(self):
        result = self.page("原有[^p2-a1]。", "[^p2-a1]: 原文", "【【blue:例子】】。",
                           note("例子", "第一行\n第二行", label="注", doubt="末字不清"))
        self.assertIn("例子</span>[^p2-a2]。", result.markdown)
        self.assertIn("[^p2-a2]: **注**　第一行\n    第二行", result.markdown)
        self.assertEqual(result.questions[0]["path"], "blocks[3]")
        self.assertNotIn("末字不清", result.markdown)

    def test_bad_metadata(self):
        for block in [note(""), note(" \n甲"), note(5), note("$$a$$"), note("部分 $x$"),
                      note("甲", ["子块"]), {"text": "甲", "target": "甲"}]:
            with self.subTest(block=block), self.assertRaises(ValueError):
                self.page("甲", block)

    def test_notebook_a2(self):
        blocks = json.loads((SKILL / "tests/notebooks/reference/A/page-002.json").read_bytes())
        page = self.page(*blocks)
        self.assertFalse(page.warnings)
        self.assertIn("。$$\n\n[^p2-a1]\n", page.markdown)
        self.assertIn("[^p2-a1]: $h^2$　", page.markdown)
        self.assertEqual(page.markdown.count("别把这一项丢了！"), 1)
        for start, end in math_spans(visible_markdown(page.markdown)):
            self.assertNotIn("[^", page.markdown[start:end])


if __name__ == "__main__":
    unittest.main()
