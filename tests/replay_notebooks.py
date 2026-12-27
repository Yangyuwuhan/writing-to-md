"""Replay the published notebook fixtures in a new directory outside the skill."""
import argparse
import json
from pathlib import Path

from smoke_support import SKILL, check, check_delivery, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True, help="new output directory")
    args = parser.parse_args()
    root = args.work.expanduser().resolve()
    if root.exists() or root.is_relative_to(SKILL):
        parser.error("--work must be a new directory outside the skill")
    root.mkdir(parents=True)
    data = SKILL / "tests/notebooks"
    library = root / "library"
    run("rules.py", "save", data / "rules/soundwalk.json",
        "--modules", data / "rules/modules.json", "--library", library)

    notes = {}
    for group, rule, pages, images, doubts in (
        ("A", "study", 6, 2, 0), ("B", "study", 8, 4, 2),
        ("C", "daily", 6, 0, 5), ("D", "soundwalk", 4, 1, 2),
        ("PDF", "study", 6, 2, 0),
    ):
        work = root / group
        source = data / "classroom.pdf" if group == "PDF" else data / "inputs" / group
        reference = data / "reference" / ("A" if group == "PDF" else group)
        run("flow.py", "start", "--work", work, "--input", source, "--rule", rule, "--library", library)
        batch = json.loads(run("flow.py", "batch", "--work", work, "--dir", reference).stdout)
        check(not batch["failed"] and len(batch["submitted"]) == pages, f"{group}: {batch}")
        result = json.loads(run("flow.py", "finish", "--work", work).stdout)
        actual = (result["pages"], result["images"], result["open_questions"])
        check(result["released"] and actual == (pages, images, doubts), f"{group}: {result}")
        notes[group] = check_delivery(work, result)
        stats = json.loads(run("flow.py", "metrics", "--work", work).stdout)
        check(stats["accepted_pages"] == pages and not stats["revisions"], f"{group}: {stats}")
        print(f"{group}: {pages} pages, {images} crops, {doubts} doubts, "
              f"{len(result['warnings'])} warnings -> {result['deliverable']}", flush=True)
    check(notes["A"].read_bytes() == notes["PDF"].read_bytes(),
          "Classroom PDF and A images produced different Markdown")
    print("ok: 24 images and the matching 6-page PDF")


if __name__ == "__main__":
    main()
