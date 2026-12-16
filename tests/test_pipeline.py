"""Draft release and cleanup"""
from __future__ import annotations

import json

from smoke_support import assemble_and_check, check, clean_fragments, fixture, ingest, run


def check_release_and_cleanup() -> None:
    with fixture() as (root, scans):
        project = ingest(root, scans, "课堂笔记")
        clean_fragments(project)
        assemble_and_check(project)
        note = (project / "draft" / "note.md").read_text(encoding="utf-8")
        check(note.startswith("<!-- page:1 -->"), "note must start with page marker")
        check("脚注[^1]" in note, "footnote should be kept")
        check("`![](figures/not-a-real-file.png)`" in note, "inline code example should be kept")

        final = project / "final"
        run("finalize.py", "--work", str(project))
        check((final / "note.md").is_file(), "final note missing")
        check((final / "figures" / "page-002-figure-1.png").is_file(), "final figure missing")
        manifest = json.loads((final / "manifest.json").read_text(encoding="utf-8"))
        check(manifest["released"] is True, "clean final should be released")
        check(manifest["pages"] == 2, "final page count")

        dry_run = run("cleanup.py", "--work", project)
        check("dry run" in dry_run.stdout, "cleanup did not report dry-run mode")
        check((project / "draft" / "note.md").is_file(), "dry-run cleanup removed the draft")

        final_note = final / "note.md"
        original = final_note.read_bytes()
        final_note.write_bytes(original + b"\nUnreviewed change\n")
        result = run("cleanup.py", "--work", project, "--apply", expect=2)
        check("does not match md_sha256" in result.stderr, "cleanup did not detect a changed release")
        check((project / "draft" / "note.md").is_file(), "failed cleanup removed the draft")
        final_note.write_bytes(original)

        run("cleanup.py", "--work", str(project), "--apply")
        check((final / "note.md").is_file(), "cleanup removed final")
        check((project / "input" / "scan-1.png").is_file(), "cleanup removed input by default")
        check(not (project / "draft").exists(), "cleanup left draft")


def check_release_gate() -> None:
    with fixture() as (root, scans):
        gate = ingest(root, scans, "门禁")
        clean_fragments(gate)
        run("assemble.py", "--work", str(gate), "--title", "课堂笔记")
        (gate / "draft" / "note.md").write_text(
            (gate / "draft" / "note.md").read_text(encoding="utf-8") + "\n::: bad\n",
            encoding="utf-8",
        )
        run("finalize.py", "--work", str(gate), expect=2)
        check(not (gate / "final").exists(), "final created despite mdcheck failure")
        run("finalize.py", "--work", str(gate), "--allow-errors")
        gate_manifest = json.loads((gate / "final" / "manifest.json").read_text(encoding="utf-8"))
        check(gate_manifest["released"] is False, "allow-errors must write released=false")
        run("cleanup.py", "--work", str(gate), expect=2)


def main() -> None:
    check_release_and_cleanup()
    check_release_gate()
    print("ok: Draft release and cleanup")


if __name__ == "__main__":
    main()
