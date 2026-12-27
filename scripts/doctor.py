#!/usr/bin/env python3
"""Environment and required-file self-check for writing-to-md.

Usage:
    python doctor.py [--work <project>] [--json]

Check Python, Pillow, the optional PDF engine, required paths, writability
and disk space. Exit code 0 means ready (warnings allowed), 1 means failure.
"""
from __future__ import annotations

import argparse
import importlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
SKILL_DIR = Path(__file__).resolve().parent.parent


def check_skill(checks: list[dict]) -> str | None:
    """Report the release version and check only the listed paths."""
    manifest = SKILL_DIR / "skill.json"
    try:
        config = json.loads(manifest.read_text(encoding="utf-8-sig"))
        files = config.get("required_files") if isinstance(config, dict) else None
        if not isinstance(files, list) or not files:
            raise ValueError("required_files 应为非空路径列表")
        for name in files:
            if not isinstance(name, str) or not name.strip() or Path(name).anchor or ".." in Path(name).parts:
                raise ValueError(f"无效的技能目录相对路径 {name!r}")
        missing = [name for name in files if not (SKILL_DIR / name).is_file()]
    except (OSError, ValueError) as exc:
        checks.append(dict(name="skill-files", status="fail", detail=f"skill.json · {exc}",
                           hint="检查技能目录下的 skill.json 及其中的 required_files。"))
        return None
    checks.append(dict(
        name="skill-files", status="fail" if missing else "ok",
        detail="缺少文件 " + "、".join(missing) if missing else f"{len(files)} 个关键文件均存在",
        hint="补齐列出的文件，或在重命名后更新 skill.json 中的路径。" if missing else "",
    ))
    version = config.get("version")
    return version if isinstance(version, str) else None


def check_work(work_value: str | None, checks: list[dict], warnings: list[dict]) -> Path:
    base = Path(work_value).expanduser().resolve() if work_value else Path.cwd().resolve()
    if base.exists() and not base.is_dir():
        checks.append({"name": "work-writable", "status": "fail", "detail": f"not a directory: {base}", "hint": ""})
        return base
    target = base if base.exists() else base.parent
    try:
        with tempfile.NamedTemporaryFile(dir=target, prefix=".doctor-probe-") as probe:
            probe.write(b"ok")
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
        available = f"{free / (1024 ** 3):.1f} GiB"
        if free < 512 * 1024 * 1024:
            warnings.append(
                {"name": "disk-space", "status": "warn", "detail": f"{available} free", "hint": "页图可能占数 MB/页"}
            )
        else:
            checks.append({"name": "disk-space", "status": "ok", "detail": available, "hint": ""})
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

    skill_version = check_skill(checks)
    check_work(args.work, checks, warnings)

    ready = all(item["status"] != "fail" for item in checks)
    if args.json:
        print(
            json.dumps(
                {
                    "ready": ready,
                    "skill": "writing-to-md",
                    "skill_version": skill_version,
                    "skill_dir": str(SKILL_DIR),
                    "checks": checks,
                    "warnings": warnings,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if skill_version:
            print(f"writing-to-md {skill_version}")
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
