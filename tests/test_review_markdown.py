"""The review pane formats a small subset and never loads page content."""
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from smoke_support import SKILL

sys.path.insert(0, str(SKILL / "scripts"))
import reader
from review_markdown import render


class Preview(unittest.TestCase):
    def test_structure(self):
        self.assertEqual(render(""), "")
        red = '<span style="color:#C00000">甲</span>'
        html = render(f"## 标题\n\n**{red}**与`**代码**`\n\n> 旁批\n> 第二行\n\n"
                      "![图 p2-1](figures/crop.png)\n\n[^p2-a1]: 注释")
        self.assertIn("<h2>标题</h2>", html)
        self.assertIn(f"<strong>{red}</strong>与<code>**代码**</code>", html)
        self.assertIn("<blockquote>旁批<br>第二行</blockquote>", html)
        self.assertIn("〔图 p2-1〕", html)
        self.assertIn("[^p2-a1]: 注释", html)

    def test_mixed_sources(self):
        html = render("$$\nx<y\n$$\n\n~~~mermaid\nA-->B\n**原样**\n~~~\n"
                      "a|b\n---|---\n$|x|$|0\n\n<table><tr><td>甲</td></tr></table>")
        self.assertIn("<pre>$$\nx&lt;y\n$$</pre>", html)
        self.assertIn("A--&gt;B\n**原样**", html)
        self.assertIn("<td>$|x|$</td><td>0</td>", html)
        self.assertIn("&lt;td&gt;甲&lt;/td&gt;", html)

    def test_untrusted_input_remains_text(self):
        html = render('## <script>alert(1)</script>\n**<img src=x>**\n'
                      '<span style="color:#123456">未知色</span>\n'
                      '<span style="color:#C00000" onclick="bad()">恶意</span>\n'
                      '![<iframe>](https://example.invalid/pic)\n'
                      '[链接](https://example.invalid)\n~~~\n</code></pre><svg onload=x>')
        for tag in ("<script", "<img", "<span", "<iframe", "<a ", "<svg"):
            self.assertNotIn(tag, html)
        self.assertNotIn("example.invalid/pic", html)
        self.assertIn("&lt;svg", html)


class Reader(unittest.TestCase):
    def test_file_associations(self):
        with TemporaryDirectory() as folder:
            path = Path(folder).resolve() / "选页 & 预览.md"
            path.touch()
            with patch("reader.os.startfile", create=True) as launch, patch("reader.sys.platform", "win32"):
                reader.open_markdown(path)
                launch.assert_called_once_with(str(path))
                launch.side_effect = OSError("no association")
                with self.assertRaisesRegex(RuntimeError, "默认阅读器"):
                    reader.open_markdown(path)
            for platform, command in (("darwin", "open"), ("linux", "xdg-open")):
                with patch("reader.sys.platform", platform), patch("reader.subprocess.run") as launch:
                    launch.return_value.returncode = 0
                    reader.open_markdown(path)
                    launch.assert_called_once_with([command, str(path)], timeout=12, check=False)
                    launch.return_value.returncode = 1
                    with self.assertRaises(RuntimeError):
                        reader.open_markdown(path)
            for invalid in (path.with_suffix(".txt"), path.with_name("未生成.md")):
                with self.assertRaises(ValueError):
                    reader.open_markdown(invalid)


if __name__ == "__main__":
    unittest.main()
