#!/usr/bin/env python3
"""Archive, split, and merge released Markdown note bundles."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True

import hwlib
from project import questions_text
from bundle import entry_text, figure_file, page_bodies, replace_ranges, sha256_file, visible_markdown
from finalize import review_text, run_mdcheck

FOOTNOTE = re.compile(r"(?<!\\)\[\^([^\s\[\]]+)\]")
DEFINITION = re.compile(r"(?m)^ {0,3}\[\^([^\s\[\]]+)\]:")
PAGE_LIST = re.compile(r"[1-9][0-9]*(?:-[1-9][0-9]*)?(?:,[1-9][0-9]*(?:-[1-9][0-9]*)?)*")


@dataclass
class Bundle:
    path: Path
    manifest: dict
    pages: list[str]
    figures: dict[str, Path]
    definitions: dict[str, tuple[int, str]]


def footnote_definitions(pages: list[str], label: Path) -> dict[str, tuple[int, str]]:
    definitions = {}
    for number, page in enumerate(pages, 1):
        for match in DEFINITION.finditer(visible_markdown(page)):
            name = match[1]
            if name in definitions:
                hwlib.fail(f"{label}: duplicate footnote definition [^{name}]")
            first_end = page.find("\n", match.end())
            first_end = first_end if first_end != -1 else len(page)
            continuation = re.match(r"(?:\n(?:[ \t]*\n)*(?: {4}|\t)[^\n]*)*", page[first_end:])
            definitions[name] = (number, page[match.start():first_end + continuation.end()])
    return definitions


def footnotes(text: str) -> list[str]:
    visible = visible_markdown(text)
    definition_positions = {match.start(1) for match in DEFINITION.finditer(visible)}
    return [match[1] for match in FOOTNOTE.finditer(visible) if match.start(1) not in definition_positions]


def check_markdown(note: Path, figures: Path, page_count: int, scratch: Path) -> tuple[Path, dict]:
    work = scratch / "check-project"
    draft = work / "draft"
    draft.mkdir(parents=True)
    hwlib.write_json(work / "project.json", {"name": "bundle-check"})
    hwlib.write_json(work / "pages/pages.json", {"pages": list(range(1, page_count + 1))})
    shutil.copy2(note, draft / "note.md")
    if figures.is_dir():
        shutil.copytree(figures, draft / "figures")
    report = run_mdcheck(work, quiet=True)
    if not report["ok"] or report["pages"] != page_count:
        errors = " | ".join(error["message"] for error in report["errors"])
        hwlib.fail(f"{note}: Markdown validation failed: {errors or 'page count mismatch'}")
    return work, report


def load_bundle(path: Path, scratch: Path) -> Bundle:
    path = path.resolve(strict=True)
    for name in ("note.md", "manifest.json", "review.md"):
        file = path / name
        if not file.is_file() or file.is_symlink():
            hwlib.fail(f"{path}: missing or linked {name}")
    manifest = hwlib.read_json(path / "manifest.json")
    if not isinstance(manifest, dict) or manifest.get("released") is not True:
        hwlib.fail(f"{path}: requires a released note bundle")
    if manifest.get("source_note") != "note.md" or manifest.get("md_sha256") != sha256_file(path / "note.md"):
        hwlib.fail(f"{path}: note.md does not match manifest")
    count = manifest.get("pages")
    if type(count) is not int or count < 1:
        hwlib.fail(f"{path}: invalid page count")
    if not isinstance(manifest.get("title"), str) or not manifest["title"].strip():
        hwlib.fail(f"{path}: missing title")
    question_count = manifest.get("open_questions")
    if type(question_count) is not int or question_count < 0:
        hwlib.fail(f"{path}: invalid open_questions")
    records = manifest.get("questions")
    if (manifest.get("protocol") != 3 or not isinstance(records, list) or len(records) != question_count
            or not isinstance(manifest.get("visual_review"), dict)
            or any(not isinstance(q, dict) or type(q.get("page")) is not int
                   or not 1 <= q["page"] <= manifest["pages"] or not isinstance(q.get("text"), str)
                   or not isinstance(q.get("path"), str) for q in records)):
        hwlib.fail(f"{path}: invalid V3 review records")
    for key in ("original_inputs", "fragments", "warnings"):
        records = manifest.get(key, [])
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            hwlib.fail(f"{path}: invalid {key}")
        manifest[key] = records
    if any(not isinstance(item.get("file"), str)
           or (item.get("sha256") is not None and not isinstance(item["sha256"], str))
           for item in manifest["original_inputs"]):
        hwlib.fail(f"{path}: invalid source filenames")
    note = hwlib.read_text(path / "note.md")
    pages = page_bodies(note, count)
    definitions = footnote_definitions(pages, path)
    for page in pages:
        for name in footnotes(page):
            if name not in definitions:
                hwlib.fail(f"{path}: missing footnote definition [^{name}]")
    figures = {
        match[1].strip(): figure_file(path, match[1].strip())
        for match in hwlib.IMAGE_RE.finditer(visible_markdown(note))
    }
    # Validate only checked, cited figure files, without following unrelated links.
    assets = scratch / "assets"
    copy_figures(figures, assets)
    check_markdown(path / "note.md", assets / "figures", count, scratch)
    return Bundle(path, manifest, pages, figures, definitions)


def copy_figures(figures: dict[str, Path], output: Path) -> None:
    (output / "figures").mkdir(parents=True, exist_ok=True)
    for relative, source in figures.items():
        destination = output / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def archive(source: Bundle, output: Path) -> None:
    output.mkdir()
    for name in ("note.md", "manifest.json", "review.md"):
        shutil.copy2(source.path / name, output / name)
    if sha256_file(output / "note.md") != source.manifest["md_sha256"]:
        hwlib.fail(f"{source.path}: note changed during archive")
    copy_figures(source.figures, output)
    hwlib.write_text(output / "README.md", entry_text(source.manifest, len(source.figures)))


def parse_pages(value: str, count: int) -> list[int]:
    if not PAGE_LIST.fullmatch(value):
        hwlib.fail(f"invalid page range: {value} (use 1-3,5)")
    selected = []
    for part in value.split(","):
        bounds = [int(number) for number in part.split("-")]
        start, end = bounds[0], bounds[-1]
        if start > end or end > count:
            hwlib.fail(f"invalid page range {part}: available pages are 1-{count}")
        selected.extend(range(start, end + 1))
    if len(set(selected)) != len(selected):
        hwlib.fail(f"duplicate page in selection: {value}")
    return selected


def selected_bodies(source: Bundle, selected: list[int]) -> list[str]:
    bodies = [source.pages[number - 1] for number in selected]
    included = set(selected)
    added = set()
    needed = [name for body in bodies for name in footnotes(body)]
    extras = []
    for name in needed:
        page, definition = source.definitions[name]
        if page not in included and name not in added:
            added.add(name)
            extras.append(definition)
            needed.extend(footnotes(definition))
    if extras:
        bodies[-1] = "\n\n".join(filter(None, [bodies[-1], *extras]))
    return bodies


def rewrite(
    text: str, source: Bundle, figures: dict[str, Path], namespace: str,
) -> str:
    edits = []
    visible = visible_markdown(text)
    for match in hwlib.IMAGE_RE.finditer(visible):
        relative = match[1].strip()
        target = f"figures/{namespace}{relative.removeprefix('figures/')}"
        figures[target] = source.figures[relative]
        if target != relative:
            edits.append((*match.span(1), target))
    if namespace:
        edits.extend((*match.span(1), f"{namespace[:-1]}-{match[1]}") for match in FOOTNOTE.finditer(visible))
    return replace_ranges(text, edits)


def fragment_records(source: Bundle) -> dict[int, dict]:
    records = {}
    for item in source.manifest["fragments"]:
        number = item.get("page")
        if type(number) is not int or number in records or not 1 <= number <= len(source.pages):
            hwlib.fail(f"{source.path}: invalid fragment page")
        confidence = item.get("confidence")
        if confidence is not None and (type(confidence) not in (int, float) or not 0 <= confidence <= 1):
            hwlib.fail(f"{source.path}: invalid confidence on page {number}")
        origin = item.get("origin")
        if origin is not None and (
            not isinstance(origin, dict) or not isinstance(origin.get("title"), str)
            or not isinstance(origin.get("md_sha256"), str)
            or type(origin.get("page")) is not int or origin["page"] < 1
            or any(origin.get(key) is not None and not isinstance(origin[key], str) for key in ("file", "file_sha256"))
        ):
            hwlib.fail(f"{source.path}: invalid origin on page {number}")
        records[number] = item
    return records


def original_page_files(source: Bundle) -> dict[int, dict]:
    files = {}
    offset = 0
    for item in source.manifest["original_inputs"]:
        count = item.get("pages")
        if type(count) is not int or not 1 <= count <= len(source.pages) - offset:
            return {}
        for index in range(1, count + 1):
            files[offset + index] = {"file": item["file"], "file_sha256": item.get("sha256"), "file_page": index}
        offset += count
    return files if offset == len(source.pages) else {}


def compose(
    selection: list[tuple[Bundle, list[int]]], title: str, output: Path, scratch: Path,
) -> None:
    output.mkdir()
    bodies, fragments, questions = [], [], []
    checked, required, warnings, modes = [], [], [], set()
    inputs = {}
    figures: dict[str, Path] = {}
    for index, (source, numbers) in enumerate(selection, 1):
        namespace = f"source-{index}/" if len(selection) > 1 else ""
        records = fragment_records(source)
        scanned = {} if any(item.get("origin") for item in records.values()) else original_page_files(source)
        known_inputs = {(item["file"], item.get("sha256")): item for item in source.manifest["original_inputs"]}
        for old_page, body in zip(numbers, selected_bodies(source, numbers)):
            page = len(bodies) + 1
            body = rewrite(body, source, figures, namespace)
            bodies.append(f"<!-- page:{page} -->" + ("\n\n" + body if body else ""))
            record = records.get(old_page, {})
            confidence = record.get("confidence")
            origin = record.get("origin")
            if origin is None:
                origin = {
                    "title": source.manifest["title"], "md_sha256": source.manifest["md_sha256"], "page": old_page,
                    **scanned.get(old_page, {}),
                }
            key = (origin.get("file"), origin.get("file_sha256"))
            if key in known_inputs:
                inputs[key] = known_inputs[key]
            else:
                inputs.update(known_inputs)
            fragments.append({"page": page, "confidence": confidence, "origin": origin})
            questions.extend(dict(q, page=page) for q in source.manifest["questions"] if q["page"] == old_page)
            warnings.extend(dict(w, page=page) for w in source.manifest["warnings"]
                            if w.get("page") == old_page and not w.get("code"))
            visual = source.manifest["visual_review"]
            modes.add(visual["mode"])
            if old_page in visual["checked"]:
                checked.append(page)
            if old_page in visual["required"]:
                required.append(page)

    note = output / "note.md"
    text = "\n\n".join(bodies) + "\n"
    hwlib.write_text(note, text)
    copy_figures(figures, output)
    work, report = check_markdown(note, output / "figures", len(bodies), scratch)
    hwlib.write_text(work / "checks/questions.md", questions_text(questions))
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    manifest = {
        "title": title, "generated_at": stamp, "source_note": "note.md", "pages": len(bodies),
        "protocol": 3, "questions": questions, "warnings": warnings + report["warnings"],
        "review_mode": next(iter(modes)) if len(modes) == 1 else "mixed",
        "visual_review": dict(checked=checked, unreviewed=[p for p in range(1, len(bodies)+1) if p not in checked],
                              mode=next(iter(modes)) if len(modes) == 1 else "mixed",
                              required=required, pending=sorted(set(required) - set(checked))),
        "fragments": fragments, "open_questions": len(questions), "original_inputs": list(inputs.values()),
        "released": True, "released_at": stamp, "md_sha256": sha256_file(note), "deliverable": "markdown",
    }
    hwlib.write_json(output / "manifest.json", manifest)
    hwlib.write_text(output / "review.md", review_text(work, report, manifest, len(figures), len(text.splitlines())))
    hwlib.write_text(output / "README.md", entry_text(manifest, len(figures)))


def publish(staged: list[tuple[str, Path]], into: Path) -> list[Path]:
    created = []
    try:
        for title, package in staged:
            base = hwlib.sanitize_project_name(title)
            index = 0
            while True:
                destination = into / (f"{base} ({index})" if index else base)
                try:
                    destination.mkdir()
                except FileExistsError:
                    index += 1
                else:
                    break
            created.append(destination)
            # Publish the entry page only after the files it links to are in place.
            for item in sorted(package.iterdir(), key=lambda path: path.name == "README.md"):
                item.rename(destination / item.name)
    except BaseException:
        for destination in reversed(created):
            shutil.rmtree(destination)
        raise
    return created


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    archive_args = commands.add_parser("archive", help="copy a released bundle to the library")
    archive_args.add_argument("bundle", type=Path)
    split_args = commands.add_parser("split", help="create one or more bundles from page ranges")
    split_args.add_argument("bundle", type=Path)
    split_args.add_argument("--part", nargs=2, action="append", required=True, metavar=("PAGES", "TITLE"))
    merge_args = commands.add_parser("merge", help="combine whole bundles in the given order")
    merge_args.add_argument("bundles", nargs="+", type=Path)
    merge_args.add_argument("--title", required=True)
    for command in (archive_args, split_args, merge_args):
        command.add_argument("--into", required=True, type=Path)
    args = parser.parse_args()

    try:
        into = args.into.expanduser().resolve()
        input_paths = args.bundles if args.command == "merge" else [args.bundle]
        if args.command == "merge" and len(input_paths) < 2:
            hwlib.fail("merge requires at least two input bundles")
        input_paths = [path.expanduser().resolve(strict=True) for path in input_paths]
        if any(hwlib.is_within(into, path) for path in input_paths):
            hwlib.fail("output directory must be outside the input bundles")
        with TemporaryDirectory(prefix="w2md-check-") as temp:
            scratch = Path(temp)
            sources = [load_bundle(path, scratch / f"source-{index}") for index, path in enumerate(input_paths)]
            if args.command != "archive":
                for source in sources:
                    fragment_records(source)
            if args.command == "split":
                jobs = [(title.strip(), [(sources[0], parse_pages(pages, len(sources[0].pages)))])
                        for pages, title in args.part]
            elif args.command == "merge":
                jobs = [(args.title.strip(), [(source, list(range(1, len(source.pages) + 1))) for source in sources])]
            else:
                jobs = [(sources[0].manifest["title"], [])]
            if any(not title for title, _ in jobs):
                hwlib.fail("output title must not be empty")
            into.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(prefix=".w2md-package-", dir=into) as temp_out:
                staged = []
                for index, (title, selection) in enumerate(jobs):
                    output = Path(temp_out) / f"package-{index}"
                    if selection:
                        compose(selection, title, output, scratch / f"output-{index}")
                    else:
                        archive(sources[0], output)
                    load_bundle(output, scratch / f"verify-{index}")
                    staged.append((title, output))
                paths = publish(staged, into)
    except (OSError, UnicodeError, ValueError) as exc:
        hwlib.fail(str(exc))
    print(json.dumps({"outputs": [str(path) for path in paths]}, ensure_ascii=True))


if __name__ == "__main__":
    main()
