#!/usr/bin/env python3
"""Archive, split and merge notes. Library metadata lives outside the exported folders."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote

sys.dont_write_bytecode = True

import document
import hwlib
import mdcheck
from assemble import source_digest
from bundle import (
    DEFINITION, FOOTNOTE, export_name, figure_file, figure_name, footnote_refs, page_bodies,
    numbered_name, release_paths, replace_ranges, sha256_file, visible_markdown,
)
from finalize import review_text
from project import verify_png
from revisions import source_array

PAGE_LIST = re.compile(r"[1-9][0-9]*(?:-[1-9][0-9]*)?(?:,[1-9][0-9]*(?:-[1-9][0-9]*)?)*")


@dataclass
class Bundle:
    path: Path
    manifest: dict
    pages: list[str]
    figures: dict[str, tuple[Path, str]]
    definitions: dict[str, tuple[int, str]]
    arrays: dict[int, bytes]


def footnote_definitions(pages: list[str]) -> dict[str, tuple[int, str]]:
    """Collect text for cross-page splits after mdcheck has validated all IDs."""
    definitions = {}
    for number, page in enumerate(pages, 1):
        for match in DEFINITION.finditer(visible_markdown(page)):
            name = match[1]
            first_end = page.find("\n", match.end())
            first_end = first_end if first_end != -1 else len(page)
            continuation = re.match(r"(?:\n(?:[ \t]*\n)*(?: {4}|\t)[^\n]*)*", page[first_end:])
            definitions[name] = (number, page[match.start():first_end + continuation.end()])
    return definitions


def check_markdown(note: Path, page_count: int) -> dict:
    report = mdcheck.check(note, page_count)
    if not report["ok"]:
        errors = " | ".join(error["message"] for error in report["errors"])
        hwlib.fail(f"{note}: Markdown validation failed: {errors}")
    return report


def read_manifest(file: Path) -> dict:
    if file.resolve() != file or not file.is_file():
        hwlib.fail(f"{file}: missing or linked manifest")
    manifest = hwlib.read_json(file)
    if not isinstance(manifest, dict) or manifest.get("released") is not True:
        hwlib.fail(f"{file}: requires a released note bundle")
    return manifest


def locate(path: Path) -> tuple[Path, dict, Path | None]:
    """Recognize a project, a library note, a legacy package or a detached export."""
    if (path / hwlib.PROJECT_MARKER).is_file():
        current = path / "work/manifest.json"
        if not current.exists() and (path / "final/manifest.json").is_file():
            return path / "final/note.md", read_manifest(path / "final/manifest.json"), path
        manifest = read_manifest(current)
        return release_paths(path, manifest)[1], manifest, path
    root = path.parent
    if (root / hwlib.PROJECT_MARKER).is_file() and (root / "work/manifest.json").is_file():
        manifest = read_manifest(root / "work/manifest.json")
        folder, note = release_paths(root, manifest)
        if folder == path:
            return note, manifest, root
    library = root / "work" / path.name / "manifest.json"
    if library.is_file():
        manifest = read_manifest(library)
        if manifest.get("output_name") != path.name:
            hwlib.fail(f"{path}: output directory does not match manifest")
        return path / (path.name + ".md"), manifest, None
    if (path / "manifest.json").is_file():
        project = root if path.name == "final" and (root / hwlib.PROJECT_MARKER).is_file() else None
        return path / "note.md", read_manifest(path / "manifest.json"), project

    # The user can move a clean folder without retaining any audit records.
    notes = list(path.glob("*.md"))
    if len(notes) != 1 or notes[0].resolve() != notes[0]:
        hwlib.fail(f"{path}: 单独导出的笔记目录须有一个 Markdown 文件")
    note, = notes
    count = sum(bool(mdcheck.PAGE_LINE_RE.fullmatch(line))
                for line in hwlib.scan_code(hwlib.read_text(note).splitlines())[0])
    return note, dict(title=note.stem, pages=count, source_note=note.name, md_sha256=sha256_file(note),
                      protocol=3, questions=[], open_questions=0, boundaries=[], review_mode="unknown",
                      visual_review=dict(mode="unknown", checked=[], required=[], pending=[],
                                         unreviewed=list(range(1, count + 1)))), None


def read_arrays(path: Path, manifest: dict, project: Path | None) -> dict[int, bytes]:
    """Use the matching release's page arrays, never newer unexported edits."""
    output = {}
    hashes = manifest.get("json_files", {})
    saved = path / "json"
    numbers = range(1, manifest["pages"] + 1)
    if not isinstance(hashes, dict) or (hashes and set(hashes) != {f"page-{n:03d}.json" for n in numbers}):
        hwlib.fail(f"{path}: 原页 JSON 清单无效")
    if hashes or ("released" not in manifest and saved.is_dir()):
        for n in numbers:
            file = saved / f"page-{n:03d}.json"
            if file.resolve() != file or not file.is_file():
                hwlib.fail(f"{file}: 找不到可用的原页 JSON")
            raw = file.read_bytes()
            if hashes and hashes.get(file.name) != sha256(raw).hexdigest():
                hwlib.fail(f"{file}: 原页 JSON 已修改")
            if not isinstance(document.parse(raw.decode("utf-8-sig")), list):
                hwlib.fail(f"{file}: 需要原始页数组")
            output[n] = raw
    elif project and manifest.get("source_digest") == source_digest(project):
        for n in numbers:
            file = project / hwlib.DIRS["transcripts"] / f"page-{n:03d}.doc.json"
            output[n] = source_array(file.read_bytes(), document.read_page(file, n))
        if manifest["source_digest"] != source_digest(project):
            hwlib.fail("读取期间源稿已变，请重新交付")
    else:
        hwlib.fail(f"{path}: 无法取得与成稿一致的原页 JSON，请从项目重新交付或省略 --keep-json")
    return output


def load_bundle(path: Path, keep_json=False) -> Bundle:
    note_file, manifest, project = locate(path.resolve(strict=True))
    path = note_file.parent
    if not note_file.is_file() or note_file.resolve() != note_file:
        hwlib.fail(f"{note_file}: missing or linked note")
    if manifest.get("source_note") != note_file.name or manifest.get("md_sha256") != sha256_file(note_file):
        hwlib.fail(f"{note_file}: note does not match manifest")
    count = manifest.get("pages")
    if type(count) is not int or count < 1:
        hwlib.fail(f"{path}: invalid page count")
    if not isinstance(manifest.get("title"), str) or not manifest["title"].strip():
        hwlib.fail(f"{path}: missing title")
    question_count = manifest.get("open_questions")
    if type(question_count) is not int or question_count < 0:
        hwlib.fail(f"{path}: invalid open_questions")
    records = manifest.get("questions")
    visual = manifest.get("visual_review")
    if (manifest.get("protocol") != 3 or not isinstance(records, list) or len(records) != question_count
            or not isinstance(visual, dict) or not isinstance(visual.get("mode"), str)
            or any(not isinstance(visual.get(key), list) for key in ("checked", "required", "unreviewed"))
            or any(not isinstance(q, dict) or type(q.get("page")) is not int
                   or not 1 <= q["page"] <= manifest["pages"] or not isinstance(q.get("text"), str)
                   or not isinstance(q.get("path"), str) for q in records)):
        hwlib.fail(f"{path}: invalid review records for protocol 3")
    for key in ("original_inputs", "fragments", "warnings"):
        records = manifest.get(key, [])
        if not isinstance(records, list) or not all(isinstance(item, dict) for item in records):
            hwlib.fail(f"{path}: invalid {key}")
        manifest[key] = records
    if any(not isinstance(item.get("file"), str)
           or (item.get("sha256") is not None and not isinstance(item["sha256"], str))
           for item in manifest["original_inputs"]):
        hwlib.fail(f"{path}: invalid source filenames")
    boundaries = manifest.get("boundaries", [])
    if not isinstance(boundaries, list) or any(
        not isinstance(pair, list) or len(pair) != 2 or any(type(p) is not int for p in pair)
        or not 1 <= pair[0] < pair[1] <= count or pair[1] != pair[0] + 1
        for pair in boundaries
    ):
        hwlib.fail(f"{path}: invalid handoff boundaries")
    note = hwlib.read_text(note_file)
    pages = page_bodies(note, count)
    figures = {}
    hashes = manifest.get("figures")
    for match in hwlib.IMAGE_RE.finditer(visible_markdown(note)):
        target = match[1].strip()
        if target not in figures:
            file = figure_file(path, target)
            if hashes is None:
                verify_png(file)
            figures[target] = (file, sha256_file(file))
    if hashes is not None and hashes != {file.removeprefix("figures/"): digest
                                         for file, (_, digest) in figures.items()}:
        hwlib.fail(f"{path}: figure content does not match manifest")
    check_markdown(note_file, count)
    arrays = read_arrays(path, manifest, project) if keep_json else {}
    return Bundle(path, manifest, pages, figures, footnote_definitions(pages), arrays)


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
    needed = [name for body in bodies for name in footnote_refs(visible_markdown(body))]
    extras = []
    for name in needed:
        page, definition = source.definitions[name]
        if page not in included and name not in added:
            added.add(name)
            extras.append(definition)
            needed.extend(footnote_refs(visible_markdown(definition)))
    if extras:
        bodies[-1] = "\n\n".join(filter(None, [bodies[-1], *extras]))
    return bodies


def rewrite(
    text: str, source: Bundle, figures: dict[str, tuple[Path, str]], namespace: str, page: int,
) -> str:
    edits = []
    seen = {}
    visible = visible_markdown(text)
    for match in hwlib.IMAGE_RE.finditer(visible):
        relative = match[1].strip()
        target = seen.setdefault(relative, "figures/" + figure_name(page, len(seen) + 1))
        figures[target] = source.figures[relative]
        if target != relative:
            edits.append((*match.span(1), target))
    if namespace:
        edits.extend((*match.span(1), f"{namespace}-{match[1]}") for match in FOOTNOTE.finditer(visible))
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
        numbers = item.get("source_pages", list(range(1, count + 1)))
        if (not isinstance(numbers, list) or len(numbers) != count
                or any(type(n) is not int or n < 1 for n in numbers)
                or numbers != sorted(set(numbers))):
            hwlib.fail("invalid source_pages in original_inputs")
        for index, number in enumerate(numbers, 1):
            files[offset + index] = {"file": item["file"], "file_sha256": item.get("sha256"), "file_page": number}
        offset += count
    return files if offset == len(source.pages) else {}


def write_bundle(output: Path, manifest: dict, bodies: list[str], figures: dict[str, tuple[Path, str]],
                 arrays: dict[int, bytes], *, original: bytes | None = None) -> None:
    (output / "figures").mkdir(parents=True)
    note = output / (output.name + ".md")
    if original is None:
        sections = [f"<!-- page:{page} -->" + ("\n\n" + body if body else "")
                    for page, body in enumerate(bodies, 1)]
        hwlib.write_text(note, "\n\n".join(sections) + "\n")
    else:
        note.write_bytes(original)
    for target, (source, _) in figures.items():
        shutil.copy2(source, output / target)
    json_files = {}
    if arrays:
        (output / "json").mkdir()
        for page, raw in arrays.items():
            file = output / "json" / f"page-{page:03d}.json"
            file.write_bytes(raw)
            json_files[file.name] = sha256(raw).hexdigest()

    report = check_markdown(note, len(bodies))
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    manifest = dict(manifest, generated_at=stamp, released=True, released_at=stamp, deliverable="markdown",
                    title=output.name, output_name=output.name, source_note=note.name, md_sha256=sha256_file(note),
                    figures={Path(target).name: digest for target, (_, digest) in figures.items()},
                    json_files=json_files)
    manifest["warnings"] = [w for w in manifest["warnings"] if not w.get("code")] + report["warnings"]
    state = output.parent / "work" / output.name
    hwlib.write_json(state / "manifest.json", manifest)
    link = quote(f"../../{output.name}/{note.name}")
    review = review_text(report, manifest, len(figures), len(hwlib.read_text(note).splitlines()), note_link=link)
    hwlib.write_text(state / "review.md", review)


def archive(source: Bundle, output: Path) -> None:
    """Preserve current notes byte-for-byte. Normalize old crop names on import."""
    figures = {}
    bodies = [rewrite(body, source, figures, "", page) for page, body in enumerate(source.pages, 1)]
    original = (source.path / source.manifest["source_note"]).read_bytes()
    if sha256(original).hexdigest() != source.manifest["md_sha256"]:
        hwlib.fail(f"{source.path}: note changed during archive")
    write_bundle(output, source.manifest, bodies, figures, source.arrays,
                 original=original if bodies == source.pages else None)


def compose(selection: list[tuple[Bundle, list[int]]], output: Path) -> None:
    bodies, fragments, questions, boundaries = [], [], [], []
    checked, required, warnings, modes = [], [], [], set()
    inputs = {}
    figures, arrays = {}, {}
    for index, (source, numbers) in enumerate(selection, 1):
        namespace = f"source-{index}" if len(selection) > 1 else ""
        records = fragment_records(source)
        # Only consecutive pairs that remain in order are still boundaries.
        for i, (left, right) in enumerate(zip(numbers, numbers[1:]), 1):
            if [left, right] in source.manifest.get("boundaries", []):
                boundaries.append([len(bodies) + i, len(bodies) + i + 1])
        scanned = {} if any(item.get("origin") for item in records.values()) else original_page_files(source)
        known_inputs = {(item["file"], item.get("sha256")): item for item in source.manifest["original_inputs"]}
        for old_page, body in zip(numbers, selected_bodies(source, numbers)):
            page = len(bodies) + 1
            bodies.append(rewrite(body, source, figures, namespace, page))
            if source.arrays:
                arrays[page] = source.arrays[old_page]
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
            fragments.append({"page": page, "confidence": confidence, "origin": origin,
                              **{k: record[k] for k in ("source", "source_page", "source_index", "continuation") if k in record}})
            questions.extend(dict(q, page=page) for q in source.manifest["questions"] if q["page"] == old_page)
            warnings.extend(dict(w, page=page) for w in source.manifest["warnings"] if w.get("page") == old_page)
            visual = source.manifest["visual_review"]
            modes.add(visual["mode"])
            if old_page in visual["checked"]:
                checked.append(page)
            if old_page in visual["required"]:
                required.append(page)

    manifest = {
        "pages": len(bodies), "protocol": 3, "questions": questions,
        "warnings": warnings, "boundaries": boundaries,
        "review_mode": next(iter(modes)) if len(modes) == 1 else "mixed",
        "visual_review": dict(checked=checked, unreviewed=[p for p in range(1, len(bodies)+1) if p not in checked],
                              mode=next(iter(modes)) if len(modes) == 1 else "mixed",
                              required=required, pending=sorted(set(required) - set(checked))),
        "fragments": fragments, "open_questions": len(questions), "original_inputs": list(inputs.values()),
    }
    write_bundle(output, manifest, bodies, figures, arrays)


def available_output(title: str, staging: Path, into: Path) -> Path:
    """Keep the note stem, folder, and audit directory in sync on collisions."""
    base = export_name(title)
    index, name = 1, base
    while any((root / name).exists() or (root / name).is_symlink() for root in (into, into / "work", staging)):
        index += 1
        name = numbered_name(base, index)
    return staging / name


def publish(staged: list[Path], into: Path) -> list[Path]:
    """Install each complete directory with a single rename. Roll back the group on failure."""
    state = into / "work"
    new_state = not state.exists()
    state.mkdir(exist_ok=not new_state)
    installed = []
    try:
        for package in staged:
            for source in (package.parent / "work" / package.name, package):
                destination = into / source.relative_to(package.parent)
                if destination.exists() or destination.is_symlink():
                    raise ValueError(f"目标路径已被占用 {destination}")
                source.rename(destination)
                installed.append((source, destination))
    except BaseException:
        for source, destination in reversed(installed):
            destination.rename(source)
        if new_state and not any(state.iterdir()):
            state.rmdir()
        raise
    return [into / package.name for package in staged]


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
        command.add_argument("--keep-json", action="store_true", help="include each original page array in json/")
    args = parser.parse_args()

    try:
        into = args.into.expanduser().resolve()
        input_paths = args.bundles if args.command == "merge" else [args.bundle]
        if args.command == "merge" and len(input_paths) < 2:
            hwlib.fail("merge requires at least two input bundles")
        input_paths = [path.expanduser().resolve(strict=True) for path in input_paths]
        if any(hwlib.is_within(into, path) for path in input_paths):
            hwlib.fail("output directory must be outside the input bundles")
        if (into / "work").resolve() != into / "work":
            hwlib.fail("资料库管理目录不可使用链接")
        sources = [load_bundle(path, args.keep_json) for path in input_paths]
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
            for title, selection in jobs:
                output = available_output(title, Path(temp_out), into)
                if selection:
                    compose(selection, output)
                else:
                    archive(sources[0], output)
                load_bundle(output, args.keep_json)
                staged.append(output)
            paths = publish(staged, into)
    except (OSError, UnicodeError, ValueError) as exc:
        hwlib.fail(str(exc))
    print(json.dumps({"outputs": [str(path) for path in paths]}, ensure_ascii=True))


if __name__ == "__main__":
    main()
