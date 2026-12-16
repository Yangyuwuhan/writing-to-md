#!/usr/bin/env python3
"""Run all standalone smoke groups using the current interpreter."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


GROUPS = (
    "test_document.py",
    "test_json_flow.py",
    "test_rules.py",
    "test_scenarios.py",
    "test_commands.py",
    "test_studio.py",
    "test_docs.py",
    "test_flow.py",
    "test_ingest_crop.py",
    "test_assemble.py",
    "test_mdcheck.py",
    "test_pipeline.py",
    "test_package.py",
)


def main() -> int:
    failures = []
    for group in GROUPS:
        script = Path(__file__).resolve().with_name(group)
        result = subprocess.run([sys.executable, "-B", script])
        if result.returncode:
            failures.append(group)
    if failures:
        print("failed: " + ", ".join(failures), file=sys.stderr)
        return 1
    print(f"ok: {len(GROUPS)} smoke groups passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
