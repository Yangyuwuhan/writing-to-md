#!/usr/bin/env python3
"""Remove intermediate project products after a complete release.

Usage:
    python cleanup.py --work <project>                 # dry run
    python cleanup.py --work <project> --apply         # delete intermediates
    python cleanup.py --work <project> --apply --include-input

By default final/ and input/ are kept.  input/ contains copies of the original
scans, so deleting it is opt-in.  A final deliverable must be complete before
anything is removed; --force bypasses that check explicitly.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import hwlib  # noqa: E402

INTERMEDIATE = ["pages", "transcripts", "draft", "checks"]
LEGACY = ["00-inbox", "10-pages", "30-fragments", "40-source", "50-review", "60-final"]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tree_size(path: Path) -> tuple[int, int]:
    files = 0
    total = 0
    for item in path.rglob("*"):
        if item.is_file():
            files += 1
            total += item.stat().st_size
    return files, total


def final_problems(work: Path) -> list[str]:
    final = work / hwlib.DIRS["final"]
    note = final / "note.md"
    manifest_path = final / "manifest.json"
    review = final / "review.md"
    problems: list[str] = []
    if not note.is_file():
        return [f"missing {note}"]
    if not manifest_path.is_file():
        problems.append(f"missing {manifest_path}")
    if not review.is_file():
        problems.append(f"missing {review}")
    if manifest_path.is_file():
        manifest = hwlib.read_json(manifest_path, {})
        if not isinstance(manifest, dict):
            problems.append(f"invalid {manifest_path}")
        else:
            if manifest.get("released") is not True:
                problems.append("final manifest is not released=true")
            expected = manifest.get("md_sha256")
            if not expected:
                problems.append("final manifest has no md_sha256")
            elif sha256_file(note) != expected:
                problems.append("final note.md does not match md_sha256")
    text = hwlib.read_text(note)
    figures_root = (final / "figures").resolve()
    for target in hwlib.iter_image_links(text):
        if not target.startswith("figures/") or ".." in Path(target).parts:
            problems.append(f"invalid figure link: {target}")
            continue
        path = (final / target).resolve()
        if not hwlib.is_within(path, figures_root) or not path.is_file():
            problems.append(f"missing figure: {target}")
    return problems


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--apply", action="store_true", help="actually delete; default is a dry run")
    ap.add_argument("--include-input", action="store_true", help="also delete input/ (original scans)")
    ap.add_argument("--keep", nargs="*", default=[], metavar="DIR")
    ap.add_argument("--force", action="store_true", help="clean even if the final deliverable is incomplete")
    args = ap.parse_args()

    work = hwlib.workdir(args.work, required=True)
    hwlib.require_project(work)
    final = work / hwlib.DIRS["final"]
    if not (final / "note.md").is_file():
        hwlib.fail(f"missing {final / 'note.md'}; run finalize before cleanup")

    known = set(INTERMEDIATE) | {"input"}
    keep = {name.rstrip("/\\") for name in args.keep if name.strip()}
    unknown = keep - known
    if unknown:
        hwlib.fail(f"unknown --keep value(s): {', '.join(sorted(unknown))}")

    problems = final_problems(work)
    if problems and not args.force:
        hwlib.fail("final deliverable is incomplete:\n  - " + "\n  - ".join(problems))
    if problems and args.force:
        print("warning: --force used with an incomplete final deliverable:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)

    targets = [name for name in INTERMEDIATE if name not in keep]
    if args.include_input and "input" not in keep:
        targets.insert(0, "input")
    rows = []
    for name in targets:
        path = work / name
        if path.is_symlink():
            hwlib.fail(f"refusing to delete symlink: {path}")
        if path.is_dir():
            files, size = tree_size(path)
            rows.append((name, files, size, path))
        elif path.exists():
            print(f"not a directory, left untouched: {path}")

    kept = ["final", "project.json"]
    if "input" not in targets:
        kept.append("input")
    for name in sorted(keep):
        if name not in kept:
            kept.append(name)
    print(f"project: {work}")
    print("keep: " + ", ".join(kept))
    if args.include_input and "input" not in keep:
        print("warning: input/ (original scan copies) will be deleted with --apply")
    legacy = [name for name in LEGACY if (work / name).exists()]
    if legacy:
        print("old numeric layout detected and left untouched: " + ", ".join(legacy))
    unknown_entries = sorted(
        item.name
        for item in work.iterdir()
        if item.name not in set(INTERMEDIATE) | {"input", "final", "project.json"} | set(LEGACY)
    )
    if unknown_entries:
        print("not touched: " + ", ".join(unknown_entries))

    if not rows:
        print("nothing to clean")
        return

    total = sum(row[2] for row in rows)
    for name, files, size, _ in rows:
        action = "DELETE" if args.apply else "would delete"
        print(f"  {action:<13} {name:<14} {files:>4} files  {hwlib.human_bytes(size):>9}")
    print(f"  total: {hwlib.human_bytes(total)}")

    if not args.apply:
        print("dry run; add --apply to delete (add --include-input to remove input/ too)")
        return

    for _, _, _, path in rows:
        shutil.rmtree(path)
    print(
        json.dumps(
            {
                "apply": True,
                "project": str(work),
                "kept": kept,
                "removed": [row[0] for row in rows],
                "freed_bytes": total,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
