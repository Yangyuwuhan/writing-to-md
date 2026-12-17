"""Schema, renderer and fallback regressions. Standard library only."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import rulebook as rb
import styles


class Rules(unittest.TestCase):
    def test_custom_tree(self):
        rule = rb.profile(dict(enabled=["leaf"], modules={
            "leaf": dict(title="子", parent="parent"), "parent": "父"},
            templates={"annotation": "{{label}} — {{body}}"}, options={"annotation": "template"}))
        self.assertEqual(set(rule["enabled"]), {"leaf", "parent", "annotation"})
        self.assertEqual(rb.profile(rule), rule)
        text = "<!-- wtm:leaf 原文 -->\n{{label}}\n<!-- /wtm:leaf -->"
        self.assertEqual(styles.render(text, rule), ("原文 — {{label}}", []))
        rule["enabled"] = []
        out, warnings = styles.render(text, rule)
        self.assertEqual(out, "原文\n\n{{label}}")
        self.assertTrue(warnings)

    def test_reject_invalid(self):
        for data in [
            {"modules": {"table": "冲突"}}, {"version": True}, {"enabled": "note"},
            {"options": {"font": 25}}, {"options": {"level": True}},
            {"templates": {"note": "{{body}}"}}, {"options": {"note": "template"}},
            {"overrides": {"annotation": {"parent": "note"}}},
            {"modules": {"x": {"title": "A", "parent": "missing"}}},
            {"overrides": {"question": {"example": "<!-- wtm:note -->"}}}
        ]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                styles.checked_profile(data)
        for source in ("<!-- wtm:note -->", "<!-- /wtm:note -->", "<!-- wtm:unknown -->",
                       "<!-- ink:blue -->$x<!-- /ink -->$", r"\wtmInk{red}{x}",
                       r"$\wtmInk{red}{\wtmInk{blue}{x}}$", "<!-- ink:red -->a"):
            with self.subTest(source=source), self.assertRaises(ValueError):
                styles.render(source, rb.profile({}))

    def test_color(self):
        source = r"<!-- ink:red -->x 与 $x$<!-- /ink -->，$a+\wtmInk{blue}{2ab}$"
        plain = "x 与 $x$，$a+2ab$"
        self.assertEqual(styles.render(source, rb.preset("简洁"))[0], plain)
        text, warnings = styles.render(source, rb.preset("学术"))
        self.assertIn('>x 与 $x$</span>', text)
        self.assertIn(r"$a+\textcolor{#1F6FEB}{2ab}$", text)
        self.assertFalse(warnings)
        old, warnings = styles.render(source, rb.profile(dict(options=dict(color="text"))))
        self.assertEqual((old, warnings), (text, []))
        self.assertEqual(set(rb.CHOICES["color"]), {"block", "markers", "full", "none"})
        for scene in rb.SCENES:
            self.assertIn(rb.preset(scene)["options"]["color"], rb.CHOICES["color"])
        for reader in ("math", "basic"):
            rule = rb.profile(dict(options=dict(color="full", reader=reader)))
            actual, warnings = styles.render(source, rule)
            self.assertEqual(actual, text if reader == "math" else plain)
            self.assertTrue(warnings)
        self.assertIn(r"$a+\textcolor{#1F6FEB}{2ab}$", styles.render(source, rb.preset("彩笔"))[0])
        nested = r"$\wtmInk{red}{\frac{x^{2}}{a_{i}}}$"
        self.assertEqual(styles.render(nested, rb.preset("简洁"))[0], r"$\frac{x^{2}}{a_{i}}$")
        code = chr(96) + source + chr(96) + "\n~~~\n<!-- wtm:note -->\n~~~"
        self.assertEqual(styles.render(code, rb.preset("彩笔")), (code, []))

    def test_tables(self):
        def table(body, **options):
            return styles.render("<!-- wtm:table -->\n" + body + "\n<!-- /wtm:table -->",
                                 rb.profile(dict(options=options)))[0]
        self.assertEqual(table("  | A | B\nx | 1 | 2\n^ | 3 | <"),
                         "| - | A | B |\n| --- | --- | --- |\n| x | 1 | 2 |\n| x | 3 | 3 |")
        self.assertIn(r"\begin{array}{cc}", table("$a$ | $b$\n$x$ | $y$"))
        self.assertIn("$$\nx+y\n$$", table("A | B\n1 | $$x+y$$", table="pipe"))
        self.assertNotIn("|", table("A | B\n1 | $x$", reader="basic"))
        self.assertIn("$|x|$", table("A | B\n1 | $|x|$"))
        self.assertIn("$P(A | B)$", table("A | B\n1 | $P(A | B)$"))
        with self.assertRaises(ValueError):
            table("A | B\n1")


if __name__ == "__main__":
    unittest.main()
