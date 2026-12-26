"""Exercise the installer without a network or a real virtual environment."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from smoke_support import SKILL

sys.path.insert(0, str(SKILL))
import install


class InstallTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "中文 路径"
        self.root.mkdir()

    def invoke(self, *args):
        with patch.object(install, "ROOT", self.root), patch.object(sys, "argv", ["install.py", *args]):
            install.main()

    @patch("install.find_spec", return_value=True)
    @patch("subprocess.run")
    def test_create_then_reuse(self, run, _spec):
        self.invoke("--images-only")
        create, pip, doctor = run.call_args_list
        self.assertEqual(create.args[0], [sys.executable, "-m", "venv", ".venv"])
        python = doctor.args[0][0]
        self.assertEqual(pip.args[0], [python, "-m", "pip", "install", "pillow>=10.0"])
        self.assertEqual(doctor.args[0][1:], ["scripts/doctor.py"])
        for call in run.call_args_list:
            self.assertEqual(call.kwargs, {"cwd": self.root, "check": True})

        python.parent.mkdir(parents=True)
        python.touch()
        wheels = self.root / "vendor/wheels"
        wheels.mkdir(parents=True)
        run.reset_mock()
        self.invoke("--uv")
        pip, doctor = run.call_args_list
        self.assertEqual(pip.args[0], ["uv", "pip", "install", "--python", python,
                                        "--no-index", "--find-links", wheels, "-r", "requirements.txt"])
        self.assertEqual(doctor.args[0][0], python)

    @patch("install.find_spec", return_value=None)
    @patch("shutil.which", return_value="/bin/uv")
    @patch("subprocess.run")
    def test_uv_bootstraps_without_ensurepip(self, run, _which, _spec):
        self.invoke()
        create, pip, doctor = run.call_args_list
        self.assertEqual(create.args[0], ["uv", "venv", "--python", sys.executable, ".venv"])
        self.assertEqual(pip.args[0][:5], ["uv", "pip", "install", "--python", doctor.args[0][0]])

    @patch("install.find_spec", return_value=True)
    @patch("subprocess.run")
    def test_dependency_failure_stops_before_doctor(self, run, _spec):
        run.side_effect = [None, subprocess.CalledProcessError(1, "pip")]
        with self.assertRaises(subprocess.CalledProcessError):
            self.invoke()
        self.assertEqual(run.call_count, 2)


if __name__ == "__main__":
    unittest.main()
