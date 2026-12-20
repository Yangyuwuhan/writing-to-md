"""Run every Python suite, including CLI and HTTP integration tests."""
import subprocess
import sys
from pathlib import Path
import os

base = Path(__file__).resolve().parent
bad = []
for test in sorted(base.glob("test_*.py")):
    print("==", test.name, flush=True)
    cmd = [sys.executable, "-B", "-X", "utf8", str(test)]
    if subprocess.run(cmd, cwd=base.parent, env={**os.environ,"PYTHONUTF8":"1"}).returncode:
        bad.append(test.name)
if bad:
    raise SystemExit(f"failed {bad}")
print("all Python suites passed")
