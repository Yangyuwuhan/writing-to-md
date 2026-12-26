"""End to end checks against real CLI, archived files, visual signatures and frozen rules."""
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json
import shutil
import sys
import unittest

from PIL import Image, ImageDraw
from smoke_support import SKILL, run

sys.path.insert(0, str(SKILL / "scripts"))
import flow
import finalize
import project
import rulebook
from revisions import Journal, encoded


class Workflow(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.scans = self.root / "scans"
        self.scans.mkdir()
        self.work = self.root / "笔记"
        for n in range(1, 5):
            image = Image.new("RGB", (1000, 1510), "white")
            draw = ImageDraw.Draw(image)
            draw.rectangle((100, 100, 700, 350), fill="maroon")
            draw.text((120, 500), str(n), fill="black")
            image.save(self.scans / f"{n}.png")

    def cmd(self, action, *args, error=False):
        result = run("flow.py", action, "--work", self.work, *args, expect=2 if error else 0)
        return result.stderr if error else json.loads(result.stdout)

    def save(self, page, data):
        target = self.work / "work/incoming" / f"page-{page:03d}.json"
        target.write_bytes(encoded(data))
        return target

    def basic(self, *options):
        start = self.cmd("start", "--input", self.scans, *options)
        self.assertTrue(Path(start["rule"]["document"]).is_file())
        self.assertFalse(start["warnings"])
        self.save(1, ["普通问号？ **?**", {"table":"<table><tr><td>?</td></tr></table>"}])
        self.save(2, [{"solution":[{"text":"得 3", "doubt":"原写 2。末尾字不清。"},
                                  {"text":"", "doubt":"最下一行看不清"}]}])
        self.save(3, [{"table":[100, 110, 500, 450]}, {"image":[600,130,700,250]}])
        self.save(4, ["如图所示"])
        return self.cmd("batch", "--figures", "3=1", "--tables", "1=1,3=1")

    def test_quick_and_elevation(self):
        response = self.basic()
        self.assertNotIn("review", response)
        quick = self.cmd("finish", "--title", "课堂笔记")
        self.assertFalse((self.work / "work/.cache/checks/visual-review.html").exists())
        self.assertEqual(quick["visual_review"], dict(mode="quick", required=[], checked=[], pending=[],
                                                       unreviewed=[1,2,3,4]))
        self.assertEqual(quick["open_questions"], 2)
        output = self.work / "final"
        note = (output/"note.md").read_text(encoding="utf8")
        self.assertNotIn("原写", note)
        review = (output/"review.md").read_text(encoding="utf8")
        self.assertIn("blocks[0].solution[0]", review)
        self.assertIn("最下一行看不清", review)
        self.assertIn("原写 2。末尾字不清。", review)
        self.assertIn("未登记目视复核", review)
        self.assertEqual(len(list((output/"figures").glob("*.png"))),2)
        self.assertIn("待目视复核", self.cmd("finish","--force","--review-mode","full",error=True))
        self.assertEqual(project.read(output/"manifest.json")["review_mode"], "quick")
        self.cmd("review","--checked","1-4")
        self.assertEqual(self.cmd("finish","--force","--review-mode","full")["visual_review"]["checked"], [1,2,3,4])
        self.assertEqual(len(list((self.work / "work/backups").glob("final-*"))), 1)
        self.assertEqual(project.read(output/"manifest.json")["title"], "课堂笔记")
        self.assertTrue((output/"README.md").read_text(encoding="utf8").startswith("# 课堂笔记\n"))

    def test_hidden_crops_block_release(self):
        self.cmd("start", "--input", self.scans / "1.png")
        crop = {"image": [100, 100, 500, 450]}
        self.save(1, ["```python\nprint(1)", crop])
        self.cmd("batch", "--figures", "1=1")
        self.assertIn("unclosed-fence", self.cmd("finish", error=True))
        self.assertFalse((self.work / "final").exists())
        # Even a syntactically complete fence can hide one occurrence of a reused image.
        self.save(1, ["~~~", crop, "~~~~", crop])
        self.cmd("batch", "--force")
        self.assertIn("正文图片引用与源稿不符", self.cmd("finish", error=True))
        self.assertFalse((self.work / "final").exists())
        # Only the longer plain fence closes this example.
        self.save(1, ["~~~python\n~~~text\nprint(1)\n~~~~", crop, crop])
        self.cmd("batch", "--force")
        self.assertEqual(self.cmd("finish")["images"], 1)

    def test_release_checks_manifest_and_copied_bytes(self):
        self.basic()
        self.cmd("finish")
        self.assertFalse((self.work / "work/.cache").exists())
        run("assemble.py", "--work", self.work)
        manifest = self.work / "work/.cache/draft/manifest.json"
        original = manifest.read_bytes()
        manifest.write_bytes(encoded(dict(project.read(manifest), figures={})))
        result = run("finalize.py", "--work", self.work, "--force", expect=2)
        self.assertIn("裁图清单与源稿不符", result.stderr)
        manifest.write_bytes(original)
        copy = shutil.copy2

        def damaged_copy(source, target):
            copy(source, target)
            if target.suffix == ".png":
                target.write_bytes(b"truncated")

        stderr = StringIO()
        with (
            patch.object(sys, "argv", ["finalize.py", "--work", str(self.work), "--force"]),
            patch.object(shutil, "copy2", damaged_copy),
            redirect_stderr(stderr),
            self.assertRaises(SystemExit),
        ):
            finalize.main()
        self.assertIn("裁图复制校验失败", stderr.getvalue())
        self.assertFalse(list((self.work/"work").glob(".build-*")))
        self.assertFalse(list((self.work / "work/backups").glob("final-*")))
        self.assertEqual(len(list((self.work / "final/figures").glob("*.png"))), 2)

    def test_focused_reframe_invalidation_and_restore(self):
        response = self.basic("--review-mode","focused","--debug")
        self.assertEqual([p["page"] for p in response["review"]["pages"]],[2,3,4])
        self.cmd("finish","--review-mode","quick",error=True)
        self.cmd("review","--checked","1",error=True)
        self.cmd("review","--checked","2-4")
        checked = self.cmd("finish")["visual_review"]
        self.assertEqual(checked["unreviewed"],[1])
        change = self.cmd("reframe","--page","3","--box","1=20,110,550,600","--force")
        self.assertEqual(change["revision"],2)
        self.assertEqual(self.cmd("status")["visual_review"]["pending"],[3])
        self.cmd("finish","--force",error=True)
        self.cmd("restore","--page","3","--revision","1","--force")
        doc = project.read(Journal(self.work,3).path)
        self.assertEqual(doc["blocks"][0]["table"],[100,110,500,450])
        self.assertEqual(self.cmd("status")["visual_review"]["pending"],[3])
        self.cmd("review","--checked","3")
        self.assertTrue(self.cmd("finish","--force")["released"])
        stats = project.read(self.work/"work/metrics/summary.json")
        self.assertEqual((stats["revisions"],stats["reframes"],stats["doubts"]),(2,1,2))
        self.assertGreater(stats["markdown_bytes"],0)
        self.assertNotIn("tokens",stats)

    def test_full_and_archives(self):
        response = self.basic("--review-mode","full","--debug")
        self.assertEqual(len(response["review"]["pages"]),4)
        self.cmd("review","--checked","1-4")
        self.cmd("finish","--review-mode","focused",error=True)
        journal = Journal(self.work,1)
        first = journal.path.read_bytes()
        broken = self.save(1,[{"text":"ok","old":"4"}])
        self.cmd("page","--page","1","--force","--file",broken,error=True)
        self.assertEqual(journal.path.read_bytes(),first)
        self.assertEqual(journal.versions(), [1])
        self.assertEqual(len(self.cmd("history","--page","1")["rejected"]),1)
        self.assertFalse(self.cmd("status")["visual_review"]["pending"])
        original = Path.replace

        def fail_install(src,dst):
            if Path(dst) == journal.path:
                raise OSError("simulated failure")
            return original(src,dst)

        with patch.object(Path, "replace", fail_install), self.assertRaises(OSError):
            flow.submit(self.work, 1, project.snapshot(self.work), encoded(["修订"]), force=True)
        self.assertEqual(journal.path.read_bytes(), first)
        self.assertEqual(journal.versions(), [1])
        self.cmd("page","--page","1","--force","--file",self.save(1,["替换"]))
        self.assertEqual(self.cmd("status")["visual_review"]["pending"],[1])
        self.assertEqual(journal.read(1)[0][journal.path.name], first)
        original_image = self.work / "work/pages/page-001.png"
        original_image.write_bytes((self.work/"work/pages/page-002.png").read_bytes())
        self.cmd("review","--checked","1",error=True)
        self.cmd("finish",error=True)

    def test_dropped_forms_and_snapshot(self):
        library = self.root / "lib"
        raw = dict(rulebook.library(library)["rules"]["daily"],id="diary",color="none")
        rulebook.save_rule(raw,{},library)
        self.cmd("start","--input",self.scans,"--rule","diary","--library",library,"--debug")
        rulebook.save_rule(dict(raw,color="markers"),{},library)
        self.assertEqual(project.snapshot(self.work)["color"],"none")
        for n, bad in enumerate(({"math":"x"},{"figure":[0,0,3,3]},{"table":[["a"]]},{"old":"x"}),1):
            self.save(n,[bad])
        self.cmd("batch",error=True)
        for n in range(1,5):
            self.save(n,[{"date":"三月"}, "【【red:保留原文】】"])
        self.cmd("batch")
        self.cmd("finish")
        self.assertEqual(self.cmd("metrics")["first_success_rate"],0.0)
        self.assertNotIn("【【", (self.work/"final/note.md").read_text(encoding="utf8"))
        (self.work/"work/transcripts/page-001.md").write_text("正文", encoding="utf8")
        self.assertFalse(self.cmd("status")["ready"])


if __name__ == "__main__":
    unittest.main()
