"""Named portable folders, raw page arrays, re-export conflicts and rollback."""
import codecs
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import unquote

from smoke_support import SKILL, check_delivery, make_scans, run

sys.path.insert(0, str(SKILL / "scripts"))
import bundle
import finalize
import flow
import project
from revisions import encoded


def target(report):
    link = re.search(r"\[打开正文\]\((.+?)\)", report.read_text(encoding="utf8"))[1]
    return (report.parent / unquote(link)).resolve()


class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.base = Path(directory.name).resolve()
        cls.template = cls.base / "原始"
        scans = make_scans(cls.base)
        run("flow.py", "start", "--input", scans / "scan-1.png", "--work", cls.template,
            "--library", cls.base / "lib")

    def setUp(self):
        self.work = shutil.copytree(self.template, self.base / self._testMethodName)
        self.style = project.snapshot(self.work)

    def submit(self, raw, **kwargs):
        return flow.submit(self.work, 1, self.style, raw, **kwargs)

    def test_title_and_collision(self):
        self.submit(encoded([{"heading": "【【blue:导数】】与 $n$ 次方", "ink": "red"}]))
        preexisting = self.work / "导数与 n 次方"
        preexisting.mkdir()
        marker = preexisting / "私人笔记.md"
        marker.write_text("原有内容", encoding="utf8")
        for n in (2, 3, 4):
            result = finalize.finish(self.work, new_copy=n > 2)
            note = check_delivery(self.work, result)
            self.assertEqual(note.stem, f"导数与 n 次方 ({n})")
            self.assertEqual(target(Path(result["review"])), note)
            if n > 2:
                self.assertEqual(target(Path(result["backup"]) / "work/review.md"), previous)
                self.assertTrue(previous.is_file())
            previous = note
        self.assertEqual(marker.read_text("utf8"), "原有内容")
        self.assertEqual(check_delivery(self.work, finalize.finish(self.work, force=True)), previous)

    def test_reserved_and_unsafe_names(self):
        self.submit(encoded(["不自动插入标题"]))
        special = ["work", "WORK", "CON", "CON."+"x"*80, "NUL.txt", "aux.md", "LPT3", " .. ", " ../路径\\测试 ",
                   "#别名^[]", "a:b?c*.md", "x"*250, "数学"*120, "🙌"*120]
        for title in special:
            safe = bundle.export_name(title)
            self.assertEqual(bundle.export_name(safe), safe)
            self.assertNotRegex(safe, r'[/\\:*?"<>|#\[\]\^]')
            self.assertNotIn(safe.lower(), {"work","con","nul.txt","aux","lpt3",".","..",""})
            self.assertLessEqual(len(safe.encode("utf8")), 240)
            second = bundle.numbered_name(safe, 2)
            self.assertEqual(bundle.export_name(second), second)
            self.assertTrue(second.endswith(" (2)"))
        result = finalize.finish(self.work, title="Work")
        self.assertEqual(check_delivery(self.work, result).read_text("utf8"), "<!-- page:1 -->\n\n不自动插入标题\n")
        for name in ["../x", "work", "C:\\x", "a/b", ".."]:
            with self.assertRaises(ValueError):
                bundle.release_paths(self.work, dict(output_name=name, source_note=name+".md"))

    def test_exact_json_and_restore(self):
        raw = codecs.BOM_UTF8 + b' [\r\n  "\\u6d4b\\u8bd5" ,{"text":"x", "doubt":"y"} ]  \r\n'
        self.submit(raw)
        first = finalize.finish(self.work, title="原稿 (一)", keep_json=True)
        note = check_delivery(self.work, first, keep_json=True)
        exported = note.parent / "json/page-001.json"
        self.assertEqual(exported.read_bytes(), raw)
        self.assertEqual(target(Path(first["review"])), note)
        edited = encoded(["新稿"])
        self.submit(edited, force=True)
        second = finalize.finish(self.work, force=True, keep_json=True)
        self.assertEqual(exported.read_bytes(), edited)
        self.assertEqual((Path(second["backup"]) / exported.relative_to(self.work)).read_bytes(), raw)
        run("flow.py", "restore", "--work", self.work, "--page","1","--revision","1","--force")
        finalize.finish(self.work, force=True, keep_json=True)
        self.assertEqual(exported.read_bytes(), raw)
        final = finalize.finish(self.work, force=True)
        self.assertEqual(check_delivery(self.work, final), note)
        self.assertFalse(exported.parent.exists())

    def test_protect_external_edits(self):
        self.submit(encoded([{"image":[10, 20, 900, 950]}]))
        result = finalize.finish(self.work, title="插图", keep_json=True)
        note = check_delivery(self.work, result, keep_json=True)
        files = [note, note.parent/"figures/p001-01.png", note.parent/"json/page-001.json"]
        for file in files:
            original = file.read_bytes()
            file.write_bytes(b"external edit")
            with self.assertRaisesRegex(ValueError, "--overwrite-edits"):
                finalize.finish(self.work, force=True)
            self.assertEqual(file.read_bytes(), b"external edit")
            file.write_bytes(original)
        extra = note.parent / "extra.md"
        extra.write_bytes(b"external note")
        with self.assertRaises(ValueError):
            finalize.finish(self.work, force=True)
        note.write_bytes(b"edited")
        new = finalize.finish(self.work, new_copy=True)
        self.assertEqual(note.read_bytes(), b"edited")
        self.assertEqual(extra.read_bytes(), b"external note")
        chosen = check_delivery(self.work, new)
        chosen.write_bytes(b"user changes")
        replaced = finalize.finish(self.work, title="另一个名字", force=True, overwrite_edits=True)
        self.assertEqual((Path(replaced["backup"])/chosen.relative_to(self.work)).read_bytes(), b"user changes")
        self.assertEqual(check_delivery(self.work,replaced).stem, "另一个名字")

    def test_failure_after_installing_note(self):
        self.submit(encoded(["初稿"]))
        saved = finalize.finish(self.work, title="历史", keep_json=True)
        original = [Path(saved[k]) for k in ("review", "manifest", "deliverable")]
        before = {p:p.read_bytes() for p in original}
        self.submit(encoded(["改写"]),force=True)
        move = Path.rename

        def fail_manifest(src, dst):
            if src.parent.name.startswith(".build-") and dst == original[1]:
                raise OSError("metadata failed")
            return move(src, dst)

        with patch.object(Path, "rename", fail_manifest), self.assertRaisesRegex(OSError, "metadata failed"):
            finalize.finish(self.work, title="新名字", force=True)
        for path,raw in before.items():
            self.assertEqual(path.read_bytes(), raw)
        self.assertFalse((self.work/"新名字").exists())
        self.assertTrue((original[-1].parent/"json/page-001.json").is_file())


if __name__ == "__main__":
    unittest.main()
