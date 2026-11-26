#!/usr/bin/env python3
"""Environment and skill-integrity self-check for writing-to-md.

Usage:
    python doctor.py [--work <project>] [--json]

Checks Python, Pillow, the optional PDF engine, the skill file checksums in
skill.json, the selftest image, writability and free disk space.  Exit code 0
means ready (warnings allowed); 1 means a hard failure.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import shutil
import struct
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hwlib  # noqa: E402

SKILL_DIR = hwlib.SKILL_DIR
MANIFEST = SKILL_DIR / "skill.json"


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


def check_skill(checks: list[dict]) -> None:
    issues: list[str] = []
    manifest: dict = {}
    if not MANIFEST.is_file():
        issues.append("skill.json is missing")
    else:
        try:
            manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            issues.append(f"skill.json is invalid: {exc}")
        if not isinstance(manifest, dict):
            issues.append("skill.json is not an object")
            manifest = {}
        elif manifest.get("name") != "writing-to-md":
            issues.append("skill.json name is not writing-to-md")

    files = manifest.get("files", {}) if isinstance(manifest.get("files"), dict) else {}
    if not files:
        issues.append("skill.json has no file list")
    for relative, meta in files.items():
        path = (SKILL_DIR / relative).resolve()
        if not hwlib.is_within(path, SKILL_DIR):
            issues.append(f"unsafe path in skill.json: {relative}")
            continue
        if not path.is_file():
            issues.append(f"missing: {relative}")
            continue
        expected = meta.get("sha256") if isinstance(meta, dict) else None
        if not expected:
            issues.append(f"no checksum: {relative}")
        elif sha256_file(path) != expected:
            issues.append(f"checksum mismatch: {relative}")
        expected_size = meta.get("size") if isinstance(meta, dict) else None
        if expected_size is not None and path.stat().st_size != expected_size:
            issues.append(f"size mismatch: {relative}")
    if files:
        for path in sorted((SKILL_DIR / "scripts").glob("*.py")):
            try:
                compile(path.read_text(encoding="utf-8"), str(path), "exec")
            except (OSError, UnicodeDecodeError, SyntaxError) as exc:
                issues.append(f"cannot compile {path.name}: {exc}")
    checks.append(
        {
            "name": "skill-integrity",
            "status": "fail" if issues else "ok",
            "detail": f"{len(files)} files" if not issues else "; ".join(issues[:4]),
            "hint": "skill 文件缺失或损坏，停止转录并重新解压/安装 skill" if issues else "",
        }
    )

    selftest = manifest.get("selftest", {}) if isinstance(manifest.get("selftest"), dict) else {}
    selftest_path = SKILL_DIR / "assets/selftest.png"
    image_issues: list[str] = []
    if not selftest_path.is_file():
        image_issues.append("assets/selftest.png is missing")
    else:
        try:
            width, height = png_size(selftest_path)
            if (width, height) != (selftest.get("width"), selftest.get("height")):
                image_issues.append(f"unexpected size {width}x{height}")
            if selftest.get("sha256") and sha256_file(selftest_path) != selftest["sha256"]:
                image_issues.append("checksum mismatch")
            try:
                from PIL import Image
            except ImportError:
                Image = None
            if Image is not None:
                try:
                    with Image.open(selftest_path) as image:
                        image.load()
                except Exception as exc:
                    image_issues.append(f"image cannot be opened: {exc}")
        except (OSError, ValueError) as exc:
            image_issues.append(str(exc))
    checks.append(
        {
            "name": "selftest-image",
            "status": "fail" if image_issues else "ok",
            "detail": str(selftest_path) if not image_issues else "; ".join(image_issues),
            "hint": "读图自检图损坏；停止并重新解压 skill" if image_issues else "",
        }
    )


def check_work(work_value: str | None, checks: list[dict], warnings: list[dict]) -> Path:
    base = Path(work_value).expanduser().resolve() if work_value else Path.cwd().resolve()
    if base.exists() and not base.is_dir():
        checks.append({"name": "work-writable", "status": "fail", "detail": f"not a directory: {base}", "hint": ""})
        return base
    target = base if base.exists() else base.parent
    probe = target / ".doctor-probe"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        checks.append(
            {
                "name": "work-writable",
                "status": "ok",
                "detail": str(base) if base.exists() else f"{base} (parent writable)",
                "hint": "",
            }
        )
    except OSError as exc:
        checks.append({"name": "work-writable", "status": "fail", "detail": repr(exc), "hint": "选择一个有写权限的位置"})
    try:
        free = shutil.disk_usage(target).free
        if free < 512 * 1024 * 1024:
            warnings.append(
                {"name": "disk-space", "status": "warn", "detail": f"{hwlib.human_bytes(free)} free", "hint": "页图可能占数 MB/页"}
            )
        else:
            checks.append({"name": "disk-space", "status": "ok", "detail": hwlib.human_bytes(free), "hint": ""})
    except OSError:
        pass
    return base


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    checks: list[dict] = []
    warnings: list[dict] = []

    def add(name: str, ok: bool, detail: str, hint: str = "") -> None:
        checks.append({"name": name, "status": "ok" if ok else "fail", "detail": detail, "hint": hint})

    add("python", sys.version_info >= (3, 10), sys.version.split()[0], "需要 Python >= 3.10")
    for name, module, attr, hint in (
        ("pillow", "PIL", "__version__", "pip install -r requirements.txt"),
        ("pdf-engine", "pypdfium2", "PYPDFIUM_INFO", ""),
    ):
        try:
            version = getattr(importlib.import_module(module), attr, "?")
            add(name, True, str(version), "")
        except Exception as exc:
            if name == "pdf-engine":
                warnings.append(
                    {
                        "name": name,
                        "status": "warn",
                        "detail": repr(exc),
                        "hint": "PDF 输入需要 pypdfium2；纯图片任务可继续",
                    }
                )
            else:
                add(name, False, repr(exc), hint)

    check_skill(checks)
    check_work(args.work, checks, warnings)

    ready = all(item["status"] != "fail" for item in checks)
    if args.json:
        print(
            json.dumps(
                {
                    "ready": ready,
                    "skill": "writing-to-md",
                    "skill_dir": str(SKILL_DIR),
                    "checks": checks,
                    "warnings": warnings,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        for item in checks:
            label = {"ok": "ok  ", "warn": "warn", "fail": "FAIL"}[item["status"]]
            print(f"[{label}] {item['name']:<16} {item['detail']}")
            if item["hint"] and item["status"] != "ok":
                print(f"       -> {item['hint']}")
        for item in warnings:
            print(f"[warn] {item['name']:<16} {item['detail']}")
            if item.get("hint"):
                print(f"       -> {item['hint']}")
        print("ready" if ready else "NOT READY")
    raise SystemExit(0 if ready else 1)


if __name__ == "__main__":
    main()
