"""Real CLI planning, handoff invalidation, lean projects and recoverable cleanup."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from smoke_support import check_delivery, run


class Planning(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.work = self.root / "校对 笔记"
        self.state = self.work / "work"
        self.source = self.root / "笔记.tiff"

    def flow(self, command, *args, fails=False):
        r = run("flow.py", command, "--work", self.work, *args, expect=2 if fails else 0)
        return r.stderr if fails else json.loads(r.stdout)

    def start(self, count, *args):
        frames = [Image.new("L", (40, 1500), 20 + i) for i in range(count)]
        frames[0].save(self.source, save_all=True, append_images=frames[1:])
        return self.flow("start", "--input", self.source, "--library", self.root / "lib", *args)

    def write(self, page, text):
        path = self.state / f"incoming/page-{page:03d}.json"
        path.write_text(json.dumps([text]), encoding="utf8")
        return path

    def test_hundred_pages(self):
        start = self.start(100, "--reference", "--compact")
        self.assertNotIn("page_list", start)
        self.assertEqual(start["pages"], 100)
        marker = self.state / "project.json"
        original = marker.read_bytes()
        self.flow("plan", "--workers", "0", fails=True)
        dry = self.flow("plan", "--workers", "5", "--compact", "--dry-run")
        self.assertEqual(original, marker.read_bytes())
        plan = self.flow("plan", "--workers", "5")
        self.assertEqual(plan["rounds"], 2)
        self.assertEqual(plan["boundaries"], [[p,p+1] for p in range(10, 100, 10)])
        self.assertEqual(dry["boundaries"], plan["boundaries"])
        self.assertEqual(len(plan["assignments"]), 10)
        for i, job in enumerate(plan["assignments"]):
            self.assertEqual(job["pages"], list(range(10*i+1, 10*i+11)))
            self.assertEqual((job["worker"], job["round"]), (i%5+1, i//5+1))
            self.assertEqual(dry["assignments"][i], dict(worker=job["worker"], round=job["round"],
                                                          pages=f"{10*i+1}-{10*i+10}"))
            self.assertTrue(Path(job["rule_document"]).is_file())
            for p in job["page_list"]:
                n = p["page"]
                expected = [p["image"]]
                if n > 1:
                    self.assertEqual(Path(p["previous_image"]).name, f"page-{n-1:03d}.png")
                    if n == job["pages"][0]:
                        expected.insert(0, p["previous_image"])
                self.assertEqual(p["images"], expected)
                self.assertEqual(Path(p["output_file"]), self.write(n, f"原文 {n}"))
        self.assertEqual(len(self.flow("batch")["submitted"]), 100)
        self.assertFalse(self.flow("plan", "--workers", "3")["assignments"])
        result = self.flow("finish")
        self.assertTrue(result["released"])
        self.assertEqual(result["visual_review"]["required"], [])
        self.assertEqual(result["boundaries"], plan["boundaries"])
        note = check_delivery(self.work, result)
        self.assertEqual(note.read_text("utf8").count("<!-- page:"), 100)
        self.assertEqual(set(p.name for p in self.work.iterdir()), {"work", note.parent.name})
        self.assertEqual(set(p.name for p in self.state.iterdir()),
                         {"project.json", "rule", "pages", "incoming", "transcripts", "manifest.json", "review.md"})
        self.assertFalse(list((self.state / "incoming").iterdir()))
        self.assertEqual(sum(f.is_file() for f in self.work.rglob("*")), 206)
        self.assertEqual(len(self.flow("review", "--boundaries")["pages"]), 18)

    def test_boundary_even_without_continuation(self):
        self.start(6, "--review-mode", "focused")
        plan = self.flow("plan", "--workers", "2", "--target-pages", "3")
        self.assertEqual(plan["boundaries"], [[3,4]])
        for p in range(1,7):
            self.write(p, f"内容 {p}")
        self.flow("batch")
        self.assertEqual(self.flow("status")["visual_review"]["pending"], [3,4])
        self.assertIn("待目视复核", self.flow("finish", fails=True))
        preview = self.flow("review", "--boundaries")
        self.assertEqual([p["page"] for p in preview["pages"]], [3,4])
        html = Path(preview["preview"]).read_text("utf8")
        self.assertIn("边界", html)
        self.flow("review", "--checked", "3")
        self.assertEqual(self.flow("status")["pending_boundaries"], [[3,4]])
        self.assertIn("待目视复核", self.flow("finish", fails=True))
        self.flow("review", "--checked", "4")
        self.assertTrue(self.flow("finish")["released"])
        for n in (4, 3):
            self.write(n, "修订后的文字")
            self.flow("batch", "--force")
            self.assertEqual(self.flow("status")["visual_review"]["pending"], [3,4])
            self.flow("review", "--checked", "3,4")
            self.assertEqual(self.flow("status")["pending_boundaries"], [])
        self.assertTrue(self.flow("finish", "--force")["released"])

    def test_resume_and_gaps(self):
        self.start(8, "--pages", "1-3,5-8")
        plan = self.flow("plan", "--workers", "99", "--target-pages", "1")
        self.assertEqual(plan["workers"], 7)
        self.assertNotIn([3,4], plan["boundaries"])
        self.assertIn("source-000004.png", plan["assignments"][3]["page_list"][0]["previous_image"])
        self.assertFalse(self.flow("plan", "--workers", "1")["boundaries"])
        self.write(2, "已完成")
        self.flow("batch")
        queued = self.write(5, "未提交")
        resumed = self.flow("plan", "--workers", "2")
        self.assertEqual(resumed["incoming"], [5])
        self.assertEqual(resumed["saved"], [2])
        self.assertEqual([a["pages"] for a in resumed["assignments"]], [[1],[3,4],[6,7]])
        self.assertEqual(resumed["boundaries"], [[1,2],[2,3],[4,5],[5,6]])
        self.assertEqual(resumed["assignments"][-1]["round"], 2)
        self.assertTrue(queued.exists())

    def test_partial_boundary_and_changed_original(self):
        self.start(2, "--review-mode", "focused")
        self.flow("plan", "--workers", "2", "--target-pages", "1")
        self.write(1, "上页")
        self.flow("batch")
        self.assertIn("边界", self.flow("review", "--checked", "1", fails=True))
        self.write(2, "下页")
        self.flow("batch")
        self.flow("review", "--checked", "1,2")
        self.assertFalse(self.flow("status")["pending_boundaries"])
        pages = self.state / "pages"
        (pages / "page-002.png").write_bytes((pages / "page-001.png").read_bytes())
        self.assertEqual(self.flow("status")["visual_review"]["pending"], [1,2])
        self.assertIn("重新", self.flow("review", "--checked", "1", fails=True))

    def test_reference_and_safe_cleanup(self):
        self.start(3, "--pages", "2", "--reference")
        self.assertFalse((self.state / "input").exists())
        self.source.rename(self.root / "移动.tiff")
        self.assertTrue(self.flow("status")["source_warnings"])
        self.write(1, {"image":[10,10,400,400]})
        self.flow("batch")
        self.assertFalse((self.state / ".cache").exists())
        self.flow("finish")
        self.flow("review")
        apply = ("cleanup.py", "--work", self.work, "--apply")
        self.write(1, "新稿")
        self.assertIn("未交付", run(*apply, expect=2).stderr)
        self.flow("batch", "--force")
        self.assertIn("未交付", run(*apply, expect=2).stderr)
        self.flow("finish", "--force")
        personal = self.state / ".cache/自存.md"
        personal.write_text("留下", encoding="utf8")
        run(*apply)
        self.assertTrue(personal.is_file())
        self.assertTrue(self.flow("status")["ready"])
        self.assertTrue((self.state / "pages/context/source-000001.png").is_file())
        self.assertTrue(self.flow("restore", "--page", "1", "--revision", "1", "--force"))
        self.assertEqual(self.flow("finish", "--force")["images"], 1)


if __name__ == "__main__":
    unittest.main()
