#!/usr/bin/env python3
"""Install writing-to-md in a local virtual environment and check it."""
import argparse
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images-only", action="store_true", help="skip the PDF engine")
    parser.add_argument("--uv", action="store_true", help="install dependencies with uv pip")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        parser.error("Python 3.10+ is required")

    python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        subprocess.run([sys.executable, "-m", "venv", ".venv"], cwd=ROOT, check=True)

    pip = ["uv", "pip", "install", "--python", python] if args.uv else [python, "-m", "pip", "install"]
    wheels = ROOT / "vendor" / "wheels"
    if wheels.is_dir():
        pip.extend(["--no-index", "--find-links", wheels])
    deps = ["pillow>=10.0"] if args.images_only else ["-r", "requirements.txt"]
    subprocess.run([*pip, *deps], cwd=ROOT, check=True)
    subprocess.run([python, "scripts/doctor.py"], cwd=ROOT, check=True)
    print(f"Python: {python}")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except OSError as exc:
        sys.exit(str(exc))
