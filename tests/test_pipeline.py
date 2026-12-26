"""Draft release and cleanup"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from unittest.mock import patch

from smoke_support import SKILL, assemble_and_check, check, clean_fragments, fixture, ingest, run

sys.path.insert(0, str(SKILL / "scripts"))
import assemble
import finalize


def check_release_and_cleanup() -> None:
    with fixture() as (root, scans):
        project = ingest(root, scans, "课堂笔记")
        clean_fragments(project)
        assemble_and_check(project)
        note = (project / "work/.cache/draft" / "note.md").read_text(encoding="utf-8")
        check(note.startswith("<!-- page:1 -->"), "note must start with page marker")
        check("脚注[^1]" in note, "footnote should be kept")
        check("`![](figures/not-a-real-file.png)`" in note, "inline code example should be kept")

        final = project / "final"
        run("finalize.py", "--work", str(project))
        check((final / "note.md").is_file(), "final note missing")
        check(len(list((final / "figures").glob("page-002-crop-*.png"))) == 1, "final figure missing")
        manifest = json.loads((final / "manifest.json").read_text(encoding="utf-8"))
        check(manifest["released"] is True, "clean final should be released")
        check(manifest["pages"] == 2, "final page count")

        dry_run = run("cleanup.py", "--work", project)
        check("dry run" in dry_run.stdout, "cleanup did not report dry-run mode")
        check((project / "work/.cache/draft" / "note.md").is_file(), "dry-run cleanup removed the draft")

        final_note = final / "note.md"
        original = final_note.read_bytes()
        final_note.write_bytes(original + b"\nUnreviewed change\n")
        result = run("cleanup.py", "--work", project, "--apply", expect=2)
        check("does not match md_sha256" in result.stderr, "cleanup did not detect a changed release")
        check((project / "work/.cache/draft" / "note.md").is_file(), "failed cleanup removed the draft")
        final_note.write_bytes(original)

        run("cleanup.py", "--work", str(project), "--apply")
        check((final / "note.md").is_file(), "cleanup removed final")
        check((project / "work/input" / "scan-1.png").is_file(), "cleanup removed input by default")
        check(not (project / "work/.cache/draft").exists(), "cleanup left draft")
        status = json.loads(run("flow.py", "status", "--work", project).stdout)
        check(status["ready"], "cleanup removed editable state")


def check_release_gate() -> None:
    with fixture() as (root, scans):
        gate = ingest(root, scans, "门禁")
        clean_fragments(gate)
        run("assemble.py", "--work", str(gate), "--title", "课堂笔记")
        (gate / "work/.cache/draft" / "note.md").write_text(
            (gate / "work/.cache/draft" / "note.md").read_text(encoding="utf-8") + "\n::: bad\n",
            encoding="utf-8",
        )
        run("finalize.py", "--work", str(gate), expect=2)
        check(not (gate / "final").exists(), "final created despite mdcheck failure")
        run("finalize.py", "--work", str(gate), "--allow-errors", expect=2)
        check(not (gate / "final").exists(), "stale draft released with allow-errors")
        run("assemble.py", "--work", str(gate), expect=2)
        check("::: bad" in (gate / "work/.cache/draft/note.md").read_text(encoding="utf-8"),
              "assemble overwrote a manual change")


def check_transient_finish() -> None:
    with fixture() as (root, scans):
        project = ingest(root, scans, "直接交付").resolve()
        clean_fragments(project)
        work, final = project / "work", project / "final"
        check(not (work / ".cache").exists(), "submission rendered a draft or a crop")
        result = json.loads(run("flow.py", "finish", "--work", project).stdout)
        check(result["released"] and result["images"] == 1, "quick release failed")
        check(not (work / ".cache").exists(), "quick finish left a draft or a report")
        original = (final / "manifest.json").read_bytes()
        check(json.loads(original)["source_digest"] == assemble.source_digest(project), "stale digest")
        check(not list(work.glob(".build-*")), "successful finish left temporary files")

        # A failed rename after backing up the old release must restore it.
        rename = Path.rename

        def simulate_failure(src, target):
            if src.name == "bundle" and target == final:
                raise OSError("publish failed")
            return rename(src, target)

        with patch.object(Path, "rename", simulate_failure):
            try:
                finalize.finish(project, force=True)
            except OSError as exc:
                check(str(exc) == "publish failed", str(exc))
            else:
                raise AssertionError("publish failure was ignored")
        check((final / "manifest.json").read_bytes() == original, "rollback failed")
        check(not list(work.glob(".build-*")), "failed finish left temporary files")

        # Even a new correction that arrived during validation must stop publication.
        handin = work / "incoming/page-001.json"
        current = finalize.mdcheck.check

        def late_correction(note, expected):
            handin.write_text('["更新"]', encoding="utf-8")
            return current(note, expected)

        with patch.object(finalize.mdcheck, "check", late_correction):
            try:
                finalize.finish(project, force=True)
            except ValueError as exc:
                check("已变" in str(exc), str(exc))
            else:
                raise AssertionError("late correction ignored")
        run("flow.py", "finish", "--work", project, "--force", expect=2)
        check(handin.is_file() and (final / "manifest.json").read_bytes() == original,
              "pending correction overwritten or stale release published")


def main() -> None:
    check_transient_finish()
    check_release_and_cleanup()
    check_release_gate()
    print("ok: Draft release and cleanup")


if __name__ == "__main__":
    main()
