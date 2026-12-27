"""Draft release and cleanup"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from unittest.mock import patch

from smoke_support import SKILL, assemble_and_check, check, check_delivery, clean_fragments, fixture, ingest, run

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

        # An explicit draft title overrides both the project name and the first heading.
        run("assemble.py", "--work", project, "--title", "复习提纲")
        release = json.loads(run("finalize.py", "--work", project, "--keep-json").stdout)
        final_note = check_delivery(project, release, keep_json=True)
        check(final_note == project.resolve() / "复习提纲/复习提纲.md", "draft title lost")
        check((final_note.parent / "figures/p002-01.png").is_file(), "final figure missing")
        text = final_note.read_text(encoding="utf-8")
        check("(figures/p002-01.png)" in text, "incorrect figure reference")
        check(text == note, "changing the export title altered the note")
        manifest = json.loads(Path(release["manifest"]).read_bytes())
        check(manifest["released"] is True, "clean final should be released")
        check(manifest["pages"] == 2, "final page count")

        dry_run = run("cleanup.py", "--work", project)
        check("dry run" in dry_run.stdout, "cleanup did not report dry-run mode")
        check((project / "work/.cache/draft" / "note.md").is_file(), "dry-run cleanup removed the draft")

        original = final_note.read_bytes()
        final_note.write_bytes(original + b"\nUnreviewed change\n")
        result = run("cleanup.py", "--work", project, "--apply", expect=2)
        check("does not match md_sha256" in result.stderr, "cleanup did not detect a changed release")
        check((project / "work/.cache/draft" / "note.md").is_file(), "failed cleanup removed the draft")
        final_note.write_bytes(original)

        run("cleanup.py", "--work", str(project), "--apply")
        check_delivery(project, release, keep_json=True)
        check(final_note.read_bytes() == original, "cleanup changed the final note")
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
        for options in ((), ("--allow-errors",)):
            run("finalize.py", "--work", gate, *options, expect=2)
            check(list(gate.iterdir()) == [gate / "work"], f"stale draft published with {options}")
            for name in ("manifest.json", "review.md"):
                check(not (gate / "work" / name).exists(), f"{name} created despite stale draft")
        run("assemble.py", "--work", str(gate), expect=2)
        check("::: bad" in (gate / "work/.cache/draft/note.md").read_text(encoding="utf-8"),
              "assemble overwrote a manual change")


def check_transient_finish() -> None:
    with fixture() as (root, scans):
        project = ingest(root, scans, "直接交付").resolve()
        clean_fragments(project)
        work = project / "work"
        check(not (work / ".cache").exists(), "submission rendered a draft or a crop")
        result = json.loads(run("flow.py", "finish", "--work", project).stdout)
        check(result["released"] and result["images"] == 1, "quick release failed")
        check(not (work / ".cache").exists(), "quick finish left a draft or a report")
        note = check_delivery(project, result)
        final = note.parent
        check(final == project / "课堂笔记", "quick finish ignored the first heading")
        manifest = Path(result["manifest"])
        files = (note, final / "figures/p002-01.png", manifest, Path(result["review"]))
        original = {p: p.read_bytes() for p in files}
        check(json.loads(original[manifest])["source_digest"] == assemble.source_digest(project), "stale digest")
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
        for path, data in original.items():
            check(path.read_bytes() == data, f"rollback failed for {path}")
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
        check(handin.read_text(encoding="utf-8") == '["更新"]', "pending correction overwritten")
        for path, data in original.items():
            check(path.read_bytes() == data, f"stale release published to {path}")


def main() -> None:
    check_transient_finish()
    check_release_and_cleanup()
    check_release_gate()
    print("ok: Draft release and cleanup")


if __name__ == "__main__":
    main()
