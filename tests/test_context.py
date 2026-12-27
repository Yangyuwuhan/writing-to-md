"""Check cross-page transcription when the source and project page numbers differ."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from smoke_support import check_delivery, run


class Context(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.work = self.root / "笔记"
        self.source = self.root / "原稿.tiff"
        frames = [Image.new("L", (100, 1500), i * 30) for i in range(1, 6)]
        frames[0].save(self.source, save_all=True, append_images=frames[1:])

    def flow(self, command, *args, expect=0):
        result = run("flow.py", command, "--work", self.work, *args, expect=expect)
        return json.loads(result.stdout)

    def test_nonconsecutive_and_split(self):
        start = self.flow("start", "--input", self.source, "--pages", "2-3,5",
                          "--review-mode", "focused", "--library", self.root / "rules")
        pages = start["page_list"]
        self.assertEqual([p["source_page"] for p in pages], [2, 3, 5])
        self.assertEqual(self.flow("context", "--pages", "1,3")["page_list"], [pages[0], pages[2]])
        for n, item in enumerate(pages, 1):
            images = [item["image"]] if n == 2 else [item["previous_image"], item["image"]]
            self.assertEqual(item["images"], images)
            self.assertEqual(Path(item["output_file"]), self.work / "work/incoming" / f"page-{n:03d}.json")
            with Image.open(item["previous_image"]) as previous:
                self.assertEqual(previous.getpixel((0, 0))[0], 30 * (item["source_page"] - 1))
        self.assertEqual(pages[1]["previous_image"], pages[0]["image"])
        second, = self.flow("context", "--pages", "2")["page_list"]
        self.assertEqual(second["images"], [pages[0]["image"], pages[1]["image"]])

        for item, block in zip(pages, [
            {"solution": "因此得到结论。", "continuation": True},
            {"solution": "原稿写了续字。", "label": "续", "continuation": True},
            "下一题。",
        ]):
            Path(item["output_file"]).write_text(json.dumps([block]), encoding="utf8")
        self.flow("batch")
        status = self.flow("status")
        self.assertEqual(status["continuations"], [1, 2])
        self.assertEqual(status["visual_review"]["pending"], [1, 2])
        self.flow("review", "--checked", "1-2")
        result = self.flow("finish")
        self.assertTrue(result["released"])
        note = check_delivery(self.work, result)
        text = note.read_text(encoding="utf8")
        self.assertNotIn("**解**", text)
        self.assertIn("**续**", text)
        self.assertEqual(text.count("<!-- page:"), 3)
        manifest = json.loads(Path(result["manifest"]).read_bytes())
        self.assertEqual([(f["source_index"], f["continuation"]) for f in manifest["fragments"]],
                         [(2, True), (3, True), (5, False)])
        split = run("package.py", "split", note.parent, "--part", "3,1", "选页", "--into", self.root / "库")
        part = Path(json.loads(split.stdout)["outputs"][0])
        fragments = json.loads((part.parent / "work" / part.name / "manifest.json").read_bytes())["fragments"]
        self.assertEqual([f["origin"]["file_page"] for f in fragments], [5, 2])

    def test_first_source_page_cannot_continue(self):
        first, = self.flow("start", "--input", self.source, "--pages", "1",
                           "--library", self.root / "rules")["page_list"]
        self.assertEqual(first["images"], [first["image"]])
        Path(first["output_file"]).write_text('[{"solution":"x","continuation":true}]', encoding="utf8")
        self.assertIn("原稿首页", self.flow("batch", expect=2)["failed"][0]["error"])

    def test_damaged_previous_page(self):
        first, second = self.flow("start", "--input", self.source, "--pages", "2-3",
                                  "--library", self.root / "rules")["page_list"]
        for item in (first, second):
            Path(item["output_file"]).write_text('["正文"]', encoding="utf8")
        self.flow("batch")
        for item in (first, second):
            previous = Path(item["previous_image"])
            saved = previous.read_bytes()
            previous.write_bytes(b"invalid")
            result = run("flow.py", "context", "--work", self.work, "--pages", str(item["page"]), expect=2)
            self.assertIn(previous.name, result.stderr)
            self.assertFalse(self.flow("status")["ready"])
            previous.write_bytes(saved)
        self.assertTrue(self.flow("status")["ready"])


if __name__ == "__main__":
    unittest.main()
