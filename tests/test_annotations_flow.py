"""Check arrow footnotes in released notes and after a targeted resubmission."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image
from smoke_support import check_delivery, run


class ArrowNotes(unittest.TestCase):
    def test_release_and_resubmit(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            scans, work = root / "pages.tiff", root / "project"
            # No low-resolution or blank-page warnings should trigger focused review.
            image = Image.new("L", (800, 1600), 150)
            image.save(scans, save_all=True, append_images=[image])

            def flow(action, *args):
                return json.loads(run("flow.py", action, "--work", work, *args).stdout)

            def save(page, blocks):
                path = work / "work/incoming" / f"page-{page:03d}.json"
                path.write_text(json.dumps(blocks), encoding="utf-8")

            flow("start", "--input", scans, "--review-mode", "focused", "--library", root / "rules")
            save(1, [{"solution": [
                r"$$\frac{4h+【【red:h^2】】}{h}$$",
                {"annotation": "别把这一项丢了！", "target": "$h^2$", "ink": "red", "label": ""},
            ]}])
            save(2, ["函数在闭区间上连续。取 $x=2$。", {"annotation": "不能漏", "target": "闭区间"},
                     {"annotation": "代入", "target": "$x=2$"}])
            flow("batch")
            result = flow("finish")
            self.assertTrue(result["released"])
            note = check_delivery(work, result)
            first, second = note.read_text(encoding="utf-8").split("<!-- page:2 -->")
            self.assertIn(r"\frac{4h+\textcolor{#C00000}{h^2}}{h}$$", first)
            self.assertRegex(first, r"\$\$\n+\[\^p1-a1\](?!:)")
            self.assertRegex(first, r"(?m)^\[\^p1-a1\]: .*别把这一项丢了！")
            self.assertIn("闭区间[^p2-a1]上连续。", second)
            self.assertIn("$x=2$[^p2-a2]。", second)
            self.assertIn("[^p2-a1]: ", second)
            self.assertIn("[^p2-a2]: ", second)

            save(1, ["甲和甲", {"annotation": "看这里", "target": "甲", "label": ""}])
            batch = flow("batch", "--pages", "1", "--force")
            self.assertTrue(batch["submitted"][0]["warnings"])
            self.assertEqual(flow("status")["visual_review"]["pending"], [1])
            run("flow.py", "finish", "--work", work, "--force", expect=2)
            self.assertEqual(note.read_text(encoding="utf-8").split("<!-- page:2 -->")[0], first)
            self.assertFalse((work / "work/.cache/draft/note.md").exists())
            draft = Path(batch["review"]["markdown"]).read_text(encoding="utf-8")
            self.assertIn("> 看这里", draft)
            self.assertNotIn("[^p1-", draft)

            save(1, ["订正"])
            flow("batch", "--pages", "1", "--force")
            result = flow("finish", "--force")
            self.assertTrue(result["released"])
            self.assertEqual(check_delivery(work, result), note)
            revised, unchanged = note.read_text(encoding="utf-8").split("<!-- page:2 -->")
            self.assertNotIn("[^p1-", revised)
            self.assertNotIn("别把这一项丢了", revised)
            self.assertEqual(unchanged, second)


if __name__ == "__main__":
    unittest.main()
