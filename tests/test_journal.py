"""Submission ownership, revision integrity and recovery in transcription projects."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from smoke_support import SKILL, make_scans, run

sys.path.insert(0, str(SKILL / "scripts"))
import finalize
import flow
import planning
import project
from revisions import Journal, consume_incoming, encoded


class PageJournal(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name).resolve()
        cls.scans = make_scans(cls.root)
        cls.template = cls.root / "空项目"
        run("flow.py", "start", "--input", cls.scans, "--work", cls.template,
            "--library", cls.root / "lib")

    def setUp(self):
        self.work = shutil.copytree(self.template, self.root / self._testMethodName)
        self.state = self.work / "work"
        self.incoming = self.state / "incoming"
        self.journal = Journal(self.work, 1)
        self.style = project.snapshot(self.work)

    def test_partial_batch_and_external_files(self):
        first = self.incoming / "page-001.json"
        second = self.incoming / "page-002.json"
        first.write_bytes(encoded(["第一页"]))
        invalid = b'["unfinished"'
        second.write_bytes(invalid)
        result = json.loads(run("flow.py", "batch", "--work", self.work, expect=2).stdout)
        self.assertEqual([r["page"] for r in result["submitted"]], [1])
        self.assertEqual([r["page"] for r in result["failed"]], [2])
        self.assertFalse(first.exists())
        self.assertEqual(second.read_bytes(), invalid)
        self.assertEqual(list(self.journal.folder.iterdir()), [self.journal.path])
        self.assertFalse((self.state / "history").exists())
        self.assertFalse((self.state / "metrics").exists())

        external = self.root / "外部"
        external.mkdir()
        source = external / second.name
        raw = encoded(["第二页"])
        source.write_bytes(raw)
        run("flow.py", "batch", "--work", self.work, "--dir", external)
        self.assertEqual(source.read_bytes(), raw)
        self.assertEqual(second.read_bytes(), invalid)
        source.write_bytes(encoded(["更正"]))
        second.write_bytes(source.read_bytes())
        run("flow.py", "page", "--work", self.work, "--page", "2", "--file", source, "--force")
        self.assertEqual(source.read_bytes(), encoded(["更正"]))
        self.assertEqual(second.read_bytes(), source.read_bytes())
        journal = Journal(self.work, 2)
        self.assertEqual(project.read(journal.path)["blocks"], ["更正"])
        self.assertEqual(list(journal.root.iterdir()), [journal.version(1)])
        self.assertEqual(project.read(journal.version(1))["blocks"], ["第二页"])

    def test_new_edit_during_acknowledgement(self):
        path = self.incoming / "page-001.json"
        submitted, newer = encoded(["已提交"]), encoded(["新稿"])
        path.write_bytes(submitted)
        rename = Path.rename

        def edit_before_move(src, dst):
            if src == path:
                src.write_bytes(newer)
            return rename(src, dst)

        with patch.object(Path, "rename", edit_before_move):
            self.assertFalse(consume_incoming(self.work, 1, path, submitted))
        self.assertEqual(path.read_bytes(), newer)
        self.assertEqual(list(self.incoming.iterdir()), [path])

    def test_unchanged_handin_and_locked_inbox(self):
        page = self.incoming / "page-001.json"
        page.write_bytes(encoded(["原文"]))
        with patch.object(Path, "rename", side_effect=PermissionError("busy")):
            args = SimpleNamespace(work=self.work, dir=None, pages=None, force=False, figures=None, tables=None)
            response = flow.batch(args)
        self.assertFalse(response["failed"])
        self.assertIn("临时稿未清理", response["submitted"][0]["warnings"][0])
        self.assertTrue(page.exists())
        first = self.journal.path.read_bytes()
        self.assertFalse(flow.status(self.work)["ready"])
        run("flow.py", "batch", "--work", self.work, "--force")
        self.assertFalse(page.exists())
        self.assertFalse(self.journal.root.exists())
        self.assertEqual(self.journal.path.read_bytes(), first)

    def test_wrong_case_blocks_plan_and_finish(self):
        for page in (1, 2):
            flow.submit(self.work, page, self.style, encoded(["已保存"]))
        self.assertTrue(flow.status(self.work)["ready"])
        malformed = self.incoming / "PAGE-001.JSON"
        raw = encoded(["未提交的修订"])
        malformed.write_bytes(raw)
        with self.assertRaisesRegex(ValueError, malformed.name):
            planning.plan(self.work, 2)
        with self.assertRaisesRegex(ValueError, malformed.name):
            finalize.finish(self.work)
        self.assertEqual(malformed.read_bytes(), raw)
        self.assertEqual(list(self.work.iterdir()), [self.state])
        self.assertFalse((self.state / "manifest.json").exists())

    def test_corrupt_archive_cannot_replace_current(self):
        journal = self.journal
        flow.submit(self.work, 1, self.style, encoded(["一稿"]))
        first = journal.path.read_bytes()
        flow.submit(self.work, 1, self.style, encoded(["二稿"]), force=True)
        current = journal.path.read_bytes()
        self.assertEqual(journal.version(1).read_bytes(), first)
        self.assertEqual(journal.read(1)[1]["files"], {journal.path.name: sha256(first).hexdigest()})
        journal.version(1).write_bytes(encoded(dict(json.loads(first), blocks=["未经校验的修改"])))
        with self.assertRaisesRegex(ValueError, "校验"):
            journal.read(1)
        self.assertIn("error", journal.describe()["revisions"][0])
        run("flow.py", "restore", "--work", self.work, "--page", "1", "--revision", "1",
            "--force", expect=2)
        self.assertEqual(journal.path.read_bytes(), current)
        self.assertFalse(journal.version(2).exists())

    def test_restore_with_damaged_current(self):
        journal = self.journal
        flow.submit(self.work, 1, self.style, encoded(["原稿"]), confidence=0.85)
        first = journal.path.read_bytes()
        flow.submit(self.work, 1, self.style, encoded(["二稿"]), force=True)
        doc = project.read(journal.path)
        unsigned = {k: doc[k] for k in ("version", "page", "blocks", "confidence")}
        for altered in (unsigned, dict(doc, blocks=["页稿被改写"])):
            with self.subTest(fields=altered.keys()):
                journal.path.write_bytes(encoded(altered))
                self.assertNotIn(1, flow.status(self.work)["completed"])
                with self.assertRaises(ValueError):
                    flow.submit(self.work, 1, self.style, encoded(["重交"]), force=True)
                self.assertEqual(journal.path.read_bytes(), encoded(altered))
        damaged = b'{"version":'
        journal.path.write_bytes(damaged)
        self.assertNotIn(1, flow.status(self.work)["completed"])
        history = json.loads(run("flow.py", "history", "--work", self.work, "--page", "1").stdout)
        self.assertIsNone(history["current"])
        self.assertTrue(history["current_error"])
        self.assertEqual(history["revisions"][0]["revision"], 1)
        self.assertNotIn("error", history["revisions"][0])
        restore = ("flow.py", "restore", "--work", self.work, "--page", "1", "--revision", "1")
        run(*restore, expect=2)
        self.assertEqual(journal.path.read_bytes(), damaged)
        result = json.loads(run(*restore, "--force").stdout)
        self.assertEqual(result["revision"], 3)
        self.assertEqual(journal.versions(), [1, 3])
        self.assertIsNone(journal.describe()["current_error"])
        recovered = json.loads(journal.read(result["revision"])[0][journal.path.name])
        self.assertEqual((recovered["event"], recovered["restored_from"]), ("restore", 1))
        self.assertEqual((recovered["blocks"], recovered["confidence"]), (["原稿"], 0.85))
        self.assertEqual(journal.version(1).read_bytes(), first)
        self.assertEqual([f.read_bytes() for f in journal.root.glob("damaged-*.json")], [damaged])
        self.assertFalse(list(self.incoming.iterdir()))

    def test_debug_and_failed_install(self):
        work = self.root / "调试"
        run("flow.py", "start", "--input", self.scans, "--work", work, "--debug",
            "--library", self.root / "lib")
        journal = Journal(work, 1)
        style = project.snapshot(work)
        invalid = b'["unfinished"'
        with self.assertRaises(ValueError):
            flow.submit(work, 1, style, invalid)
        rejected, = journal.describe()["rejected"]
        self.assertEqual(project.read(Path(rejected))["source"], invalid.decode())
        original = b' [ "first" ]\r\n'
        flow.submit(work, 1, style, original)
        first = journal.path.read_bytes()
        raw = journal.root / "raw"
        self.assertEqual((raw / "v0001.json").read_bytes(), original)
        replace = Path.replace

        def fail_install(src, dst):
            if dst == journal.path:
                raise OSError("install failed")
            return replace(src, dst)

        update = encoded(["新稿"])
        with patch.object(Path, "replace", fail_install), self.assertRaisesRegex(OSError, "install failed"):
            flow.submit(work, 1, style, update, force=True)
        self.assertEqual(journal.path.read_bytes(), first)
        self.assertFalse(journal.version(1).exists())
        self.assertEqual(list(raw.iterdir()), [raw / "v0001.json"])
        self.assertEqual(list(journal.folder.iterdir()), [journal.path])
        self.assertEqual(flow.submit(work, 1, style, update, force=True)["revision"], 2)
        self.assertEqual(journal.version(1).read_bytes(), first)
        self.assertEqual((raw / "v0002.json").read_bytes(), update)


if __name__ == "__main__":
    unittest.main()
