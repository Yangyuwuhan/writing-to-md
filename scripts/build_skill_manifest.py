#!/usr/bin/env python3
"""Write or check skill.json, the runtime integrity manifest.

Usage:
    python build_skill_manifest.py          # write skill.json
    python build_skill_manifest.py --check  # verify only, no writes

The manifest has no version field on purpose: this skill is still in development.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True

SKILL_DIR = Path(__file__).resolve().parent.parent
MANIFEST = SKILL_DIR / "skill.json"

REQUIRED = [
    "SKILL.md",
    "requirements.txt",
    "install.sh",
    "install.ps1",
    "assets/selftest.png",
    "assets/modules.json",
    "references/output-spec.md",
    "references/styles.md",
    "references/modules.md",
    "references/json.md",
    "references/handbook.md",
    "references/testing.md",
    "references/operations.md",
    "references/troubleshooting.md",
    "references/prompts/recognize.md",
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()[:24]
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG file")
    width, height = struct.unpack(">II", data[16:24])
    return int(width), int(height)


def build() -> dict:
    files: dict[str, dict] = {}
    missing: list[str] = []
    paths = list(REQUIRED)
    paths += [p.relative_to(SKILL_DIR).as_posix() for p in (SKILL_DIR / "studio").rglob("*") if p.is_file()]
    paths += [f"scripts/{path.name}" for path in sorted((SKILL_DIR / "scripts").glob("*.py"))]
    for relative in sorted(set(paths)):
        path = SKILL_DIR / relative
        if not path.is_file():
            missing.append(relative)
            continue
        files[relative] = {"sha256": sha256_file(path), "size": path.stat().st_size}
    if missing:
        raise SystemExit("error: missing required skill files: " + ", ".join(missing))
    width, height = png_size(SKILL_DIR / "assets/selftest.png")
    return {
        "name": "writing-to-md",
        "files": files,
        "selftest": {
            "file": "assets/selftest.png",
            "sha256": files["assets/selftest.png"]["sha256"],
            "width": width,
            "height": height,
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    expected = build()
    if args.check:
        if not MANIFEST.is_file():
            raise SystemExit("error: skill.json is missing")
        try:
            current = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"error: cannot read skill.json: {exc}")
        if current != expected:
            raise SystemExit("error: skill.json is stale; run build_skill_manifest.py")
        print("ok: skill.json matches all required files")
        return

    MANIFEST.write_text(json.dumps(expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"ok: wrote {MANIFEST}")


if __name__ == "__main__":
    main()
