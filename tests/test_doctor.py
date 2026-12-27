"""Installation checks inspect paths only, independently of the transcription pipeline."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from smoke_support import SKILL


class FileCheck(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.skill = self.root / "skill"
        self.skill.mkdir()
        self.manifest = self.skill / "skill.json"
        shutil.copyfile(SKILL / "skill.json", self.manifest)
        self.files = json.loads(self.manifest.read_bytes())["required_files"]
        for name in self.files:
            dest = self.skill / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(SKILL / name, dest)

    def command(self, script, *args, expected=0):
        run = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", self.skill / "scripts" / script, *args],
            cwd=self.root, capture_output=True, encoding="utf-8",
        )
        self.assertEqual(run.returncode, expected, (run.stdout, run.stderr))
        return json.loads(run.stdout)

    def file_check(self, expected=0):
        report = self.command("doctor.py", "--json", expected=expected)
        self.assertEqual(report["ready"], expected == 0)
        return next(check for check in report["checks"] if check["name"] == "skill-files")

    def test_release_version_comes_from_manifest(self):
        config = json.loads(self.manifest.read_bytes())
        self.assertRegex(config["version"], r"^\d+\.\d+\.\d+$")
        config["version"] = "1.2.34"
        self.manifest.write_text(json.dumps(config), encoding="utf-8")
        self.assertEqual(self.command("doctor.py", "--json")["skill_version"], config["version"])

    def test_checks_names_only(self):
        # Only the doctor and its path list need readable contents for this check.
        for name in self.files:
            if name != "scripts/doctor.py":
                (self.skill / name).write_bytes(b"not valid code (\r\n")
        (self.skill / "scripts/extra.py").write_bytes(b"(")
        self.assertEqual(self.file_check()["status"], "ok")

    def test_required_files_cover_builtin_rules(self):
        for rule in (SKILL / "rules").glob("*/rule.json"):
            self.assertIn(rule.relative_to(SKILL).as_posix(), self.files)
            for key in json.loads(rule.read_bytes())["modules"]:
                self.assertIn(f"modules/{key}.json", self.files)
        (self.skill / "modules/image.json").unlink()
        self.assertIn("modules/image.json", self.file_check(expected=1)["detail"])

    def test_writability_check_preserves_existing_files(self):
        work = self.root / "work"
        work.mkdir()
        marker = work / ".doctor-probe"
        marker.write_bytes(b"keep")
        self.assertTrue(self.command("doctor.py", "--json", "--work", work)["ready"])
        self.assertEqual(list(work.iterdir()), [marker])
        self.assertEqual(marker.read_bytes(), b"keep")

    def test_reports_all_missing_files_and_rejects_directory(self):
        for name in ("scripts/hwlib.py", "scripts/ingest.py", "assets/selftest.png"):
            (self.skill / name).unlink()
        (self.skill / "scripts/ingest.py").mkdir()
        result = self.file_check(expected=1)
        for name in ("scripts/hwlib.py", "scripts/ingest.py", "assets/selftest.png"):
            self.assertIn(name, result["detail"])

    def test_bad_file_list(self):
        for value in (b"{", b'{"required_files":[]}', b'{"required_files":["../other"]}'):
            self.manifest.write_bytes(value)
            self.assertIn("skill.json", self.file_check(expected=1)["detail"])
        self.manifest.unlink()
        self.assertIn("skill.json", self.file_check(expected=1)["detail"])

    def test_start_after_edits_without_rebuilding(self):
        before = self.manifest.read_bytes()
        renderer = self.skill / "scripts/styles.py"
        renderer.write_bytes((renderer.read_text(encoding="utf8") + "\n# locally edited\n").replace(
            "\n", "\r\n").encode())
        (self.skill / "SKILL.md").write_text("Custom instructions", encoding="utf8")
        result = self.command("flow.py", "start", "--input", self.skill / "assets/selftest.png",
                              "--work", self.root / "project", "--library", self.root / "library")
        self.assertEqual(result["pages"], 1)
        self.assertEqual(self.manifest.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
