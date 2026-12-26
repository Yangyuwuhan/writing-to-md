"""Run directly with the project's Python environment."""
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from smoke_support import SKILL

sys.path.insert(0, str(SKILL / "scripts"))
import crop_review
from visual_review import reminders


class Review(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        from pathlib import Path
        self.root = Path(tmp.name).resolve()
        self.page = self.root / "work/pages/page-001.png"
        self.figure = self.root / "work/.cache/draft/figures/test.png"
        for path in (self.page, self.figure):
            path.parent.mkdir(parents=True)
        Image.new("RGB", (400, 400), "green").save(self.page)
        Image.new("RGB", (200, 200), "blue").save(self.figure)
        self.boxes = {"test.png": [250, 250, 750, 750]}

    def test_review_hints_follow_page_content(self):
        diary = reminders("4 月 6 日", {"date": 1, "text": 3, "ink": 2})
        self.assertIn("日期", "".join(diary))
        self.assertNotIn("题号", "".join(diary))
        self.assertIn("题号", "".join(reminders("练习", {"question": 1})))

    def test_compare_and_refresh(self):
        before = [p.read_bytes() for p in (self.page, self.figure)]
        out = crop_review.build(self.root, 1, self.boxes)
        self.assertEqual(out, self.root / "work/.cache/checks/crops/page-001.png")
        with Image.open(out) as image:
            self.assertEqual(image.getpixel((230, 300)), (0, 128, 0))
            self.assertEqual(image.getpixel((259, 300)), (237, 71, 53))
            self.assertEqual(image.getpixel((1080, 300)), (0, 0, 255))
        self.assertEqual(before, [p.read_bytes() for p in (self.page, self.figure)])
        Image.new("RGB", (4000, 600), "red").save(self.figure)
        self.assertEqual(crop_review.build(self.root, 1, self.boxes), out)
        with Image.open(out) as image:
            self.assertEqual(image.getpixel((1080, 300)), (255, 0, 0))
        self.assertIsNone(crop_review.build(self.root, 1, {}))
        self.assertFalse(out.exists())

    def test_multiple_and_page_edges(self):
        Image.new("RGB", (10, 10), "black").save(self.figure.with_name("second.png"))
        self.boxes["second.png"] = [0, 0, 1000, 1000]
        with Image.open(crop_review.build(self.root, 1, self.boxes)) as image:
            self.assertEqual(image.getpixel((1080, 860)), (0, 0, 0))
            self.assertEqual(image.getpixel((159, 860)), (237, 71, 53))

    def test_invalid_inputs(self):
        for name in ("../test.png", "/test.png", "a\\test.png", "a:b.png"):
            with self.assertRaises(ValueError):
                crop_review.build(self.root, 1, {name: [0, 0, 100, 100]})
        with patch.object(crop_review, "MAX_PIXELS", 10), self.assertRaises(ValueError):
            crop_review.build(self.root, 1, self.boxes)
        with self.assertRaises(ValueError):
            crop_review.build(self.root, 1, {"test.png": [0, 0, 1001, 500]})
        self.figure.unlink()
        with self.assertRaises(FileNotFoundError):
            crop_review.build(self.root, 1, self.boxes)

    def test_dense_pages_use_consecutive_sheet_numbers(self):
        boxes = {f"image-{n}.png": [20+n, 10, 990, 970] for n in range(33)}
        with patch.object(crop_review, "build") as build:
            sheets = crop_review.sheets(self.root, 1, boxes)
            self.assertEqual(len(sheets), 3)
            self.assertEqual([(len(c.args[2]), c.kwargs["offset"]) for c in build.call_args_list],
                             [(16, 0), (16, 16), (1, 32)])
        out = crop_review.build(self.root, 1, self.boxes, offset=16)
        self.assertEqual(out.name, "page-001-from-017.png")


if __name__ == "__main__":
    unittest.main()
