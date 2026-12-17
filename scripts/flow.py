#!/usr/bin/env python3
"""Start a project, record page transcripts, inspect progress, and release."""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True

import hwlib
import styles
import document
from assemble import FRAGMENT_RE, check_format, fragment_paths, page_format

PAGE_COMMENT = re.compile(r"<!--\s*page\s*:")


def run_step(script: str, *args: str) -> str:
    result = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(Path(__file__).with_name(script)), *args],
        capture_output=True,
        encoding="utf-8",
    )
    if result.stderr:
        print(result.stderr.rstrip(), file=sys.stderr)
    if result.returncode:
        if result.stdout:
            print(result.stdout.rstrip(), file=sys.stderr)
        hwlib.fail(f"{script} failed with exit code {result.returncode}")
    return result.stdout


def read_json(path: Path):
    def invalid_constant(value: str):
        raise ValueError(f"{path}: invalid JSON constant {value}")

    return json.loads(path.read_text(encoding="utf-8"), parse_constant=invalid_constant)


def load_style(path: Path, *, required: bool = False) -> dict:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        if required:
            raise
        return styles.profile({})
    try:
        return styles.checked_profile(json.loads(text))
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def project_pages(work: Path) -> list[dict]:
    marker = work / hwlib.PROJECT_MARKER
    if not isinstance(read_json(marker), dict):
        raise ValueError(f"{marker}: expected a JSON object")
    path = work / hwlib.DIRS["pages"] / "pages.json"
    data = read_json(path)
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, list) or not pages:
        raise ValueError(f"{path}: expected a nonempty pages list")
    for number, item in enumerate(pages, 1):
        if not isinstance(item, dict) or type(item.get("page")) is not int or item["page"] != number:
            raise ValueError(f"{path}: expected page {number} at position {number}")
    return pages


def start(args: argparse.Namespace) -> dict:
    style = load_style(args.style.expanduser(), required=True) if args.style else styles.profile({})
    work = args.work.expanduser().resolve() if args.work else None
    if work is not None and work.exists() and (not work.is_dir() or any(work.iterdir())):
        raise ValueError(f"--work must be new or empty: {work}")
    preflight = work or Path.cwd()
    while not preflight.parent.exists():
        preflight = preflight.parent
    doctor = json.loads(run_step("doctor.py", "--json", "--work", str(preflight)))
    options = ["--work", str(work)] if work is not None else []
    result = json.loads(run_step("ingest.py", "--input", str(args.input), *options))
    work = Path(result["project"])
    hwlib.write_json(work / "style.json", style)
    marker = work / hwlib.PROJECT_MARKER
    hwlib.write_json(marker, dict(read_json(marker), transcript_format=args.format))
    result["format"] = args.format
    if args.format == "json":
        from page_schema import guide
        result["schema"] = guide(style)
    result["rule"] = style["name"]
    result["page_list"] = [
        dict(item, image=str(work / hwlib.DIRS["pages"] / f"page-{item['page']:03d}.png"))
        for item in project_pages(work)
    ]
    result["preflight_warnings"] = doctor["warnings"]
    for warning in doctor["warnings"]:
        print(f"warning: {warning['name']}: {warning['detail']}", file=sys.stderr)
    for warning in result["warnings"]:
        print(f"warning: {warning['kind']}: {warning['message']}", file=sys.stderr)
    return result


def check_confidence(value) -> None:
    if value is None:
        return
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("confidence must be a number between 0 and 1") from exc
    if isinstance(value, bool) or not 0 <= number <= 1:
        raise ValueError("confidence must be a number between 0 and 1")


def page_body(source: str, page: int, *, add_anchor: bool = False) -> str:
    first, _, body = source.partition("\n")
    marker = hwlib.PAGE_RE.fullmatch(first.strip())
    if marker:
        if int(marker[1]) != page:
            raise ValueError(f"first line must be <!-- page:{page} -->, found page {marker[1]}")
    elif add_anchor:
        body = source
    else:
        raise ValueError(f"first line must be <!-- page:{page} -->")
    if PAGE_COMMENT.search(hwlib.mask_code(body)):
        raise ValueError("page anchor must be valid and appear only once, on the first line")
    return body.strip("\n") if add_anchor else body.strip()


def save_page(path: Path, source: str, meta: dict, *, force: bool) -> None:
    sidecar = path.with_suffix(".json")
    lock = path.with_suffix(".lock")
    with lock.open("x", encoding="utf-8"):
        pass
    try:
        existing = [item for item in (path, sidecar) if item.exists() or item.is_symlink()]
        if existing and not force:
            raise ValueError(f"{existing[0]} already exists; use --force to replace the page")
        with TemporaryDirectory(prefix=f".{path.stem}-", dir=path.parent) as directory:
            temp = Path(directory)
            new_md = temp / path.name
            new_json = temp / sidecar.name
            new_md.write_text(source, encoding="utf-8", newline="\n")
            new_json.write_text(json.dumps(meta) + "\n", encoding="utf-8", newline="\n")
            backup = temp / "prior.md"
            if path in existing:
                shutil.copy2(path, backup, follow_symlinks=False)
            new_md.replace(path)
            try:
                new_json.replace(sidecar)
            except OSError:
                if path in existing:
                    backup.replace(path)
                else:
                    path.unlink()
                raise
    finally:
        lock.unlink()


def log_page_warnings(page: int, warnings: list[str]) -> None:
    for warning in warnings:
        print(f"warning: page {page}: {warning}", file=sys.stderr)


def record_page(args: argparse.Namespace) -> dict:
    work = args.work.expanduser().resolve()
    page = args.page
    if not 1 <= page <= len(project_pages(work)):
        raise ValueError(f"unexpected page {page}")
    check_confidence(args.confidence)
    style = load_style(work / "style.json")
    if args.file is None:
        source = sys.stdin.buffer.read().decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    else:
        source = args.file.expanduser().read_text(encoding="utf-8-sig")
    folder = work / hwlib.DIRS["transcripts"]
    mode = page_format(work)
    stem = f"page-{page:03d}"
    path = folder / (stem + (".doc.json" if mode == "json" else ".md"))
    for candidate in fragment_paths(folder):
        match = FRAGMENT_RE.fullmatch(candidate.name)
        if match and int(match[1]) == page and candidate != path:
            raise ValueError(f"rename {candidate.name} to {path.name} before writing page {page}")
    if mode != "json" and (args.figures is not None or args.tables is not None):
        raise ValueError("图表计数只适用于 JSON 页")
    if mode == "json":
        blocks = document.parse(source)
        result = document.Page(blocks, style, page)
        for key, expected, actual in (
            ("image", args.figures, len(result.figure_boxes)),
            ("table", args.tables, result.counts.get("table", 0)),
        ):
            if expected is not None and (expected < 0 or actual != expected):
                raise ValueError(f"原稿申报 {key} {expected} 处，提交 {actual} 处。对照原图补齐或核正数量，勿将表格改成文字")
        doc = dict(version=document.VERSION, page=page, confidence=args.confidence, blocks=blocks)
        lock = folder / (stem+".lock")
        with lock.open("x"):
            pass
        try:
            if (path.exists() or path.is_symlink()) and not args.force:
                raise ValueError(f"{path} 已存在，替换时加 --force")
            result.materialize(work)
            hwlib.write_json(path, doc)
        finally:
            lock.unlink()
        log_page_warnings(page, result.warnings)
        review = []
        if result.counts.get("mermaid"):
            review.append("核对节点、分支文字和箭头方向，在支持 Mermaid 的阅读器复查。")
        if result.counts.get("table"):
            review.append('核对表内上下标与笔色。局部旁注留在原格，如 "正文【red:旁注】"。')
        if result.boxes:
            review.append("打开 draft/figures 下的裁图核对边缘、箭头和旁注。截断时扩大 image 框并重交。")
        return dict(page=page, transcript=str(path), counts=result.counts, review=review,
                    figures=list(result.boxes), warnings=result.warnings)
    body = page_body(source, page, add_anchor=True)
    _, warnings = styles.render(body.strip(), style)
    marker = f"<!-- page:{page} -->\n"
    meta = {"page": page, "confidence": args.confidence}
    save_page(path, marker + ("\n" + body + "\n" if body.strip() else ""), meta, force=args.force)
    log_page_warnings(page, warnings)
    return dict(meta, project=str(work), transcript=str(path), metadata=str(path.with_suffix(".json")), warnings=warnings)


def status(work: Path) -> dict:
    expected = [item["page"] for item in project_pages(work)]
    folder = work / hwlib.DIRS["transcripts"]
    completed = []
    issues = []
    warnings = []
    fragments = {}
    invalid = set()
    try:
        style = load_style(work / "style.json")
    except (OSError, ValueError) as exc:
        issues.append({"code": "invalid-style", "message": str(exc)})
        style = None
    mode = page_format(work)
    counts = {}
    for path in fragment_paths(folder):
        match = FRAGMENT_RE.fullmatch(path.name)
        page = int(match[1]) if match else None
        if page not in expected:
            issues.append({"code": "unexpected-fragment", "page": page, "path": str(path)})
        elif page in fragments:
            invalid.add(page)
            issues.append({"code": "duplicate-fragment", "page": page, "path": str(path)})
        else:
            fragments[page] = path
    for page in expected:
        image = work / hwlib.DIRS["pages"] / f"page-{page:03d}.png"
        if not image.is_file():
            invalid.add(page)
            issues.append({"code": "missing-image", "page": page, "path": str(image)})
        path = fragments.get(page)
        if path is None:
            path = folder / (f"page-{page:03d}" + (".doc.json" if mode == "json" else ".md"))
            issues.append({"code": "missing-fragment", "page": page, "path": str(path)})
            continue
        try:
            check_format(path, mode)
            if mode == "json":
                doc = document.read_page(path, page)
                if style is not None:
                    result = document.Page(doc["blocks"], style, page)
                    counts[page] = result.counts
                    warnings.extend(dict(page=page, message=w) for w in result.warnings)
                    if page not in invalid:
                        completed.append(page)
                continue
            body = page_body(path.read_text(encoding="utf-8-sig"), page)
            if style is not None:
                _, hints = styles.render(body, style)
                warnings.extend(dict(page=page, message=hint) for hint in hints)
            sidecar = path.with_suffix(".json")
            if sidecar.exists() or sidecar.is_symlink():
                meta = read_json(sidecar)
                if not isinstance(meta, dict):
                    raise ValueError(f"{sidecar.name}: expected a JSON object")
                number = meta.get("page")
                if number is not None and (type(number) is not int or number != page):
                    raise ValueError(f"{sidecar.name}: expected page {page}")
                check_confidence(meta.get("confidence"))
        except (OSError, ValueError) as exc:
            invalid.add(page)
            issues.append({"code": "invalid-fragment", "page": page, "path": str(path), "message": str(exc)})
        if page not in invalid and style is not None:
            completed.append(page)
    return {
        "project": str(work),
        "expected": expected,
        "format": mode, "counts": counts,
        "completed": completed,
        "pending": [page for page in expected if page not in completed],
        "issues": issues,
        "warnings": warnings,
        "ready": not issues,
    }


def finish(args: argparse.Namespace) -> dict:
    work = args.work.expanduser().resolve()
    report = status(work)
    if not report["ready"]:
        for issue in report["issues"]:
            print(json.dumps(issue, ensure_ascii=False), file=sys.stderr)
        raise ValueError("project is incomplete or invalid; inspect flow.py status")
    final = work / hwlib.DIRS["final"]
    if final.exists() and not args.force:
        raise ValueError(f"{final} already exists; use --force to replace it")
    options = ["--work", str(work)]
    if args.force:
        options.append("--force")
    assembly_options = ["--title", args.title] if args.title is not None else []
    assembly = json.loads(run_step("assemble.py", *options, *assembly_options))
    for warning in assembly["style_warnings"]:
        print(f"warning: {warning}", file=sys.stderr)
    release = run_step("finalize.py", *options)
    check = read_json(work / hwlib.DIRS["checks"] / "mdcheck.json")
    for warning in check["warnings"]:
        print(f"warning: {warning['code']}: {warning['message']}", file=sys.stderr)
    for line in release.splitlines():
        if line.startswith("{"):
            result = json.loads(line)
            if "released" in result:
                return dict(result, draft=assembly["draft"], style_warnings=assembly["style_warnings"],
                            check_warnings=check["warnings"])
    raise ValueError("finalize.py did not return release metadata")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    starting = commands.add_parser("start", help="run preflight and ingest scans")
    starting.add_argument("--input", type=Path, required=True)
    starting.add_argument("--work", type=Path)
    starting.add_argument("--style", type=Path)
    starting.add_argument("--format", choices=["json", "md"], default="json")
    page = commands.add_parser("page", help="validate and write a page from a UTF-8 file or stdin")
    page.add_argument("--work", type=Path, required=True)
    page.add_argument("--page", type=int, required=True)
    page.add_argument("--file", type=Path)
    page.add_argument("--figures", type=int, help="expected distinct non-table image crops on this JSON page")
    page.add_argument("--tables", type=int, help="expected table blocks including flowcharts and table crops")
    page.add_argument("--confidence", type=float)
    page.add_argument("--force", action="store_true")
    progress = commands.add_parser("status", help="report expected, completed and pending pages as JSON")
    progress.add_argument("--work", type=Path, required=True)
    finishing = commands.add_parser("finish", help="assemble and release after validation")
    finishing.add_argument("--work", type=Path, required=True)
    finishing.add_argument("--title")
    finishing.add_argument("--force", action="store_true")
    args = parser.parse_args()

    try:
        if args.command == "status":
            work = args.work.expanduser().resolve()
            try:
                result = status(work)
            except (OSError, ValueError) as exc:
                print(json.dumps({
                    "project": str(work), "expected": [], "completed": [], "pending": [],
                    "issues": [{"code": "invalid-project", "message": str(exc)}], "warnings": [], "ready": False,
                }, ensure_ascii=False))
                raise SystemExit(2) from exc
        else:
            result = {"start": start, "page": record_page, "finish": finish}[args.command](args)
    except (OSError, ValueError) as exc:
        hwlib.fail(str(exc))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
