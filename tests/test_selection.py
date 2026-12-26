"""Source page selection, previous-page context, and lazy PDF rasterization."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image
import pypdfium2

from smoke_support import SKILL, run

sys.path.insert(0, str(SKILL / "scripts"))
import ingest


class Selection(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.work = self.root / "笔记"

    def index(self):
        return json.loads((self.work / "work/project.json").read_bytes())

    def test_pdf_ranges(self):
        pdf = self.root / "book.pdf"
        pages = [Image.new("RGB", (80, 90), (n * 20, 0, 0)) for n in range(1, 9)]
        pages[0].save(pdf, save_all=True, append_images=pages[1:])
        loaded = []
        get = pypdfium2.PdfDocument.__getitem__

        def read(doc, i):
            loaded.append(i + 1)
            return get(doc, i)

        args = ["ingest.py", "--input", str(pdf), "--work", str(self.work), "--pages", "7,2-3,3"]
        with patch.object(sys, "argv", args), patch.object(pypdfium2.PdfDocument, "__getitem__", read), \
                redirect_stdout(StringIO()) as output:
            ingest.main()
        self.assertEqual(loaded, [1, 2, 3, 6, 7])
        self.assertEqual(json.loads(output.getvalue())["source_total"], 8)
        index = self.index()
        self.assertEqual(index["inputs"][0]["pages"], 3)
        self.assertEqual(index["inputs"][0]["source_pages"], [2, 3, 7])
        rows = index["pages"]
        self.assertEqual([r["page"] for r in rows], [1, 2, 3])
        self.assertEqual([r["source_index"] for r in rows], [2, 3, 7])
        self.assertEqual([r["previous_source_page"] for r in rows], [1, 2, 6])
        self.assertEqual([r["previous_image"] for r in rows], [
            "work/pages/context/source-000001.png", "work/pages/page-001.png", "work/pages/context/source-000006.png"])
        for r in rows:
            with Image.open(self.work / r["previous_image"]) as image:
                self.assertAlmostEqual(image.getpixel((0, 0))[0], 20 * r["previous_source_page"], delta=2)

    def test_multiframe_and_file_boundary(self):
        scans = self.root / "scans"
        scans.mkdir()
        Image.new("RGB", (10, 10), "white").save(scans / "1.jpg")
        frames = [Image.new("RGB", (10, 10), c) for c in ("blue", "red", "green")]
        frames[0].save(scans / "2.tif", save_all=True, append_images=frames[1:])
        Image.new("RGB", (10, 10), "gray").save(scans / "10.png")
        run("ingest.py", "--input", scans, "--work", self.work, "--pages", "2,3,5")
        data = self.index()
        a, middle, b = data["pages"]
        self.assertEqual(data["source_total"], 5)
        self.assertEqual([r["file"] for r in data["inputs"]], ["2.tif", "10.png"])
        self.assertFalse((self.work / "work/input/1.jpg").exists())
        self.assertEqual([(r["source"], r["source_page"]) for r in (a, b)],
                         [("2.tif", 1), ("10.png", 1)])
        self.assertEqual([(r["previous_source"], r["previous_source_page"]) for r in (a, b)],
                         [("1.jpg", 1), ("2.tif", 3)])
        self.assertEqual((middle["source_page"], middle["previous_image"]), (2, "work/pages/page-001.png"))
        with Image.open(self.work / "work/pages/page-002.png") as image:
            self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))
        self.assertNotIn("near-blank", {w["kind"] for w in data["warnings"]})
        with Image.open(self.work / b["previous_image"]) as image:
            self.assertEqual(image.getpixel((0, 0)), (0, 128, 0))

    def test_invalid_selection_can_retry(self):
        scan = SKILL / "assets/selftest.png"
        for spec in ("", "0", "2", "1,,1", "2-1", "1-999999999"):
            result = run("ingest.py", "--input", scan, "--work", self.work, "--pages", spec, expect=2)
            self.assertIn("--pages", result.stderr)
            self.assertFalse(self.work.exists())
        run("ingest.py", "--input", scan, "--work", self.work)
        page = self.index()["pages"][0]
        self.assertIsNone(page["previous_image"])
        self.assertIsNone(page["previous_source"])
        self.assertIsNone(page["previous_source_page"])
        self.assertFalse((self.work / "work/pages/context").exists())


if __name__ == "__main__":
    unittest.main()
