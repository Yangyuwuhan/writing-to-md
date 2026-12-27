#!/usr/bin/env python3
"""Start a project, record page transcripts, inspect progress, and release."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
import sys
from pathlib import Path

sys.dont_write_bytecode = True

import hwlib
from hwlib import selected
import rulebook
import project
import metrics
import planning
import document
import visual_review
from revisions import Journal, consume_incoming, encoded, now, source_array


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


def project_pages(work):
    return project.page_index(work)["pages"]


def start(args: argparse.Namespace) -> dict:
    started = now()
    work = args.work.expanduser().resolve() if args.work else None
    if work is not None and work.exists() and (not work.is_dir() or any(work.iterdir())):
        raise ValueError(f"--work must be new or empty: {work}")
    preflight = work or Path.cwd()
    while not preflight.parent.exists():
        preflight = preflight.parent
    doctor = json.loads(run_step("doctor.py", "--json", "--work", str(preflight)))
    profile = rulebook.load_rule(args.rule, args.library)
    artifacts = rulebook.artifacts(profile)
    options = ["--work", str(work)] if work is not None else []
    if args.pages is not None:
        options.extend(["--pages", args.pages])
    if args.reference:
        options.append("--reference")
    result = json.loads(run_step("ingest.py", "--input", str(args.input), *options))
    work = Path(result["project"])
    project.freeze(work, profile, artifacts, args.review_mode, started, args.debug)
    result.update(format="json", review_mode=args.review_mode, output=str(work / "work/incoming"),
                  rule=dict(id=profile["id"], name=profile["name"], document=str(work / "work/rule/RULE.md")))
    if not args.compact:
        result.update(context(work))
    result["preflight_warnings"] = doctor["warnings"]
    for warning in doctor["warnings"]:
        print(f"warning: {warning['name']}: {warning['detail']}", file=sys.stderr)
    for warning in result["warnings"]:
        print(f"warning: {warning['kind']}: {warning['message']}", file=sys.stderr)
    return result


def context(work, spec=None):
    index = project_pages(work)
    numbers = selected(spec, len(index)) if spec is not None else range(1, len(index)+1)
    return planning.task(work, index, numbers)


def check_confidence(value) -> None:
    if value is None:
        return
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("confidence must be a number between 0 and 1") from exc
    if isinstance(value, bool) or not 0 <= number <= 1:
        raise ValueError("confidence must be a number between 0 and 1")


def log_page_warnings(page: int, warnings: list[str]) -> None:
    for warning in warnings:
        print(f"warning: page {page}: {warning}", file=sys.stderr)


def prepare(journal, raw, style, *, confidence=None, figures=None, tables=None):
    page, path = journal.page, journal.path
    check_confidence(confidence)
    source = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    meta = dict(page=page, confidence=confidence)
    blocks = document.parse(source)
    result = document.Page(blocks, style, page)
    for key, expected, actual in (
        ("image", figures, len(result.figure_boxes)),
        ("table", tables, result.counts.get("table", 0)),
    ):
        if expected is not None and (expected < 0 or actual != expected):
            raise ValueError(f"原稿申报 {key} {expected} 处，提交 {actual} 处。对照原图补齐或核正数量，勿将表格改成文字")
    doc = dict(version=document.VERSION, **meta, blocks=blocks)
    return {path.name: encoded(doc)}, result, dict(page=page, transcript=str(path),
            counts=result.counts, open_questions=len(result.questions), figures=list(result.boxes), warnings=result.warnings)


def submit(work, page, style, raw, *, force=False, restored_from=None, expected=None, item=None, reframe=False,
           debug=None, **options):
    journal = Journal(work, page, debug=debug)
    with journal.writing(force) as before:
        if expected is not None and before.get(journal.path.name) != expected:
            raise ValueError("源稿已变，请重新查看对照")
        try:
            files, result, response = prepare(journal, raw, style, **options)
            item = item or project_pages(work)[page-1]
            project.page_context(work, item)
            project.check_continuation(item, result)
            response["continuation"] = result.continuation
            if result.boxes:
                result.crop_pixels((item["width"], item["height"]))
        except (ValueError, OSError) as exc:
            location = journal.reject(raw, exc)
            if location:
                raise ValueError(f"{exc} · 退回记录 {location}") from exc
            raise
        version = journal.commit(before, files, raw, restored_from, reframe=reframe)
    log_page_warnings(page, response["warnings"])
    return dict(response, **version)


def reframe(args, work, style, journal):
    if not args.force:
        raise ValueError("改框会生成新版本，确认后加 --force")
    original = journal.path.read_bytes()
    doc = document.validate_saved(document.parse(original.decode("utf-8-sig")), args.page, journal.path.name)
    page = document.Page(doc["blocks"], style, args.page)
    groups = list(page.crop_refs.values())
    changed = {}
    for option in args.box:
        match = re.fullmatch(r"(\d+)=(\d+),(\d+),(\d+),(\d+)", option)
        if not match or not 1 <= int(match[1]) <= len(groups) or int(match[1]) in changed:
            raise ValueError(f"选框无效 {option}，用对照图编号=左,上,右,下，编号不重复")
        index = int(match[1])
        box = [int(v) for v in match.groups()[1:]]
        changed[index] = dict(before=groups[index-1][0][:], after=box)
        for ref in groups[index-1]:
            ref[:] = box
    if len({tuple(group[0]) for group in groups}) != len(groups):
        raise ValueError("改框后两图坐标相同，请核对图号")
    response = submit(work, args.page, style, encoded(doc["blocks"]), force=True,
                      expected=original, reframe=True, confidence=doc["confidence"])
    response["adjusted"] = changed
    try:
        response["comparison"] = visual_review.preview(work, [args.page], style)
    except (ValueError, OSError) as exc:
        response["review_error"] = str(exc)
    return response


def record_page(args: argparse.Namespace) -> dict:
    work = args.work.expanduser().resolve()
    page = args.page
    if args.command == "history":
        project.settings(work)
        journal = Journal(work, page)
        if page < 1 or (not journal.root.is_dir() and page > len(project_pages(work))):
            raise ValueError(f"unexpected page {page}")
        return journal.describe()
    if not 1 <= page <= len(project_pages(work)):
        raise ValueError(f"unexpected page {page}")
    style = project.snapshot(work)
    if args.command == "reframe":
        return reframe(args, work, style, Journal(work, page))
    if args.command == "restore":
        journal = Journal(work, page)
        files, _ = journal.read(args.revision)
        if journal.path.name not in files:
            raise ValueError("归档缺少正文，无法恢复")
        raw = files[journal.path.name]
        doc = document.validate_saved(document.parse(raw.decode("utf-8-sig")), page, journal.path.name)
        raw, confidence = source_array(raw, doc), doc["confidence"]
        return submit(work, page, style, raw, force=args.force,
                      confidence=confidence, restored_from=args.revision)
    path = args.file.expanduser().absolute() if args.file else None
    raw = sys.stdin.buffer.read() if path is None else path.read_bytes()
    result = submit(work, page, style, raw, force=args.force, figures=args.figures,
                    tables=args.tables, confidence=args.confidence)
    if path:
        acknowledge(work, page, path, raw, result)
    return result


def acknowledge(work, page, path, raw, result):
    try:
        consume_incoming(work, page, path, raw)
    except (ValueError, OSError) as exc:
        # Submission is durable even when another application holds the file.
        warning = f"页稿已保存，临时稿未清理，请核对 {path} · {exc}"
        result["warnings"].append(warning)
        log_page_warnings(page, [warning])


def count_map(spec, pages):
    output = {}
    if spec is not None:
        for pair in spec.split(","):
            match = re.fullmatch(r"(\d+)=(\d+)", pair.strip())
            if not match or int(match[1]) not in pages or int(match[1]) in output:
                raise ValueError(f"图表计数无效 {pair}，用本批页号=数量，例如 1=2,3=1")
            output[int(match[1])] = int(match[2])
    return output


def batch(args):
    work = args.work.expanduser().resolve()
    settings = project.page_index(work)
    index = settings["pages"]
    count = len(index)
    folder = args.dir.expanduser().absolute() if args.dir else work / "work/incoming"
    resolved = folder.resolve()
    local = resolved == work / "work/incoming"
    if not folder.is_dir() or resolved == work / hwlib.DIRS["transcripts"] or (not args.dir and not local):
        raise ValueError("batch 需要 JSON 项目和独立的页数组目录")
    if args.pages is not None:
        pages = selected(args.pages, count)
    else:
        pages = project.input_numbers(folder)
        if pages and pages[-1] > count:
            raise ValueError(f"页码超出范围 {pages[-1]}")
    if not pages:
        raise ValueError("未找到 page-NNN.json 页数组")
    figures, tables = count_map(args.figures, pages), count_map(args.tables, pages)
    style = project.snapshot(work)
    submitted, failed = [], []
    for page in pages:
        try:
            path = folder / f"page-{page:03d}.json"
            raw = path.read_bytes()
            item = submit(work, page, style, raw, force=args.force, item=index[page-1], debug=settings["debug"],
                          figures=figures.get(page), tables=tables.get(page))
            if local:
                acknowledge(work, page, path, raw, item)
            submitted.append({k: item[k] for k in ("page", "revision", "counts", "warnings", "open_questions", "continuation")})
        except (ValueError, OSError) as exc:
            failed.append(dict(page=page, error=str(exc)))
    return dict(submitted=submitted, failed=failed)


def review(args):
    work = args.work.expanduser().resolve()
    report = status(work)
    spec = args.checked if args.checked is not None else args.pages
    pages = selected(spec, len(report["expected"])) if spec is not None else report["completed"]
    if args.boundaries:
        pages = sorted({p for pair in report["boundaries"] for p in pair})
        if not pages:
            raise ValueError("当前项目没有分工边界")
    invalid = sorted(set(pages) - set(report["completed"]))
    if not pages or invalid:
        raise ValueError(f"请先提交有效页并查看 status，无法复核 {invalid or report['pending']}")
    if args.checked:
        if args.open or args.serve:
            raise ValueError("--checked 不与 --open 或 --serve 同用")
        return visual_review.confirm(work, pages)
    if args.open or args.serve:
        import studio
        scope = pages if args.pages is not None or args.boundaries else None
        studio.run(work=work, pages=scope, review=True, launch=args.open)
        return {}
    return dict(visual_review.preview(work, pages, project.snapshot(work)), boundaries=report["boundaries"])


def status(work):
    return project.inspect(work)[0]


def auto_review(work, args, response):
    mode = project.review_mode(work)
    explicit = getattr(args, "review", False)
    if mode == "quick" and not explicit:
        return
    try:
        if explicit:
            required = [s["page"] for s in response["submitted"]]
        else:
            required = status(work)["visual_review"]["pending"]
        if required:
            response["review"] = visual_review.preview(work, required, project.snapshot(work))
    except (ValueError, OSError) as exc:
        response["review_error"] = str(exc)


def finish(args):
    import finalize
    work = args.work.expanduser().resolve()
    result = finalize.finish(work, title=args.title, requested=args.review_mode, force=args.force,
                             keep_json=args.keep_json, new_copy=args.new_copy, overwrite_edits=args.overwrite_edits)
    if project.settings(work)["debug"]:
        result["metrics"] = str(work / "work/metrics/summary.json")
    return result


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    starting = commands.add_parser("start", help="run preflight and ingest scans")
    starting.add_argument("--input", type=Path, required=True)
    starting.add_argument("--pages", help="original page numbers to transcribe, e.g. 2-4,7")
    starting.add_argument("--work", type=Path)
    starting.add_argument("--rule", default="study")
    starting.add_argument("--library", type=Path)
    starting.add_argument("--review-mode", choices=project.MODES, default="quick")
    starting.add_argument("--reference", action="store_true", help="keep page images without copying original files")
    starting.add_argument("--debug", action="store_true", help="keep detailed submission and timing records")
    starting.add_argument("--compact", action="store_true", help="omit page tasks, retrieve them later with context")
    plan = commands.add_parser("plan", help="assign contiguous pending pages and register review boundaries")
    plan.add_argument("--work", type=Path, required=True)
    plan.add_argument("--workers", type=int, required=True, help="maximum concurrent workers")
    plan.add_argument("--target-pages", type=int, default=planning.DEFAULT_TARGET,
                      help="approximate pages per assignment (default: %(default)s)")
    plan.add_argument("--compact", action="store_true", help="return ranges for context --pages without page tasks")
    plan.add_argument("--dry-run", action="store_true", help="inspect a plan without recording its boundaries")
    lookup = commands.add_parser("context", help="list previous and current images for a transcription task")
    lookup.add_argument("--work", type=Path, required=True)
    lookup.add_argument("--pages", help="project page numbers, e.g. 1,3-5")
    page = commands.add_parser("page", help="validate and write a page from a UTF-8 file or stdin")
    page.add_argument("--work", type=Path, required=True)
    page.add_argument("--page", type=int, required=True)
    page.add_argument("--file", type=Path)
    page.add_argument("--figures", type=int, help="expected distinct non-table image crops on this JSON page")
    page.add_argument("--tables", type=int, help="expected table blocks including flowcharts and table crops")
    page.add_argument("--confidence", type=float)
    page.add_argument("--force", action="store_true")
    adjust = commands.add_parser("reframe", help="revise numbered crops on a JSON page and refresh the comparison")
    adjust.add_argument("--work", type=Path, required=True)
    adjust.add_argument("--page", type=int, required=True)
    adjust.add_argument("--box", action="append", required=True, help="repeatable: index=left,top,right,bottom")
    adjust.add_argument("--force", action="store_true")
    for command in ("history", "restore"):
        cmd = commands.add_parser(command, help="inspect page history" if command == "history"
                                  else "restore a revision as a new submission")
        cmd.add_argument("--work", type=Path, required=True)
        cmd.add_argument("--page", type=int, required=True)
        if command == "restore":
            cmd.add_argument("--revision", type=int, required=True)
            cmd.add_argument("--force", action="store_true")
    many = commands.add_parser("batch", help="validate and archive page-NNN.json arrays independently")
    many.add_argument("--work", type=Path, required=True)
    many.add_argument("--dir", type=Path, help="external page arrays (preserved), default work/incoming is consumed")
    many.add_argument("--pages", help="subset to submit, e.g. 1,3-5")
    many.add_argument("--figures", help="expected figure counts by page, e.g. 1=2,3=1")
    many.add_argument("--tables", help="expected table counts by page, e.g. 2=1")
    many.add_argument("--force", action="store_true")
    many.add_argument("--review", action="store_true", help="generate offline comparison for submitted pages")
    inspect = commands.add_parser("review", help="compare original images and drafts or record a visual review")
    inspect.add_argument("--work", type=Path, required=True)
    choices = inspect.add_mutually_exclusive_group()
    choices.add_argument("--pages", help="subset to preview, e.g. 1,3-5")
    choices.add_argument("--checked", help="pages actually compared with the original, e.g. 1,3-5")
    choices.add_argument("--boundaries", action="store_true", help="compare both sides of worker handoffs")
    live = inspect.add_mutually_exclusive_group()
    live.add_argument("--open", action="store_true", help="start interactive review and open a local browser")
    live.add_argument("--serve", action="store_true", help="serve interactive review on loopback and print its URL")
    progress = commands.add_parser("status", help="report expected, completed and pending pages as JSON")
    progress.add_argument("--work", type=Path, required=True)
    finishing = commands.add_parser("finish", help="assemble and release after validation")
    finishing.add_argument("--work", type=Path, required=True)
    finishing.add_argument("--title")
    from finalize import export_options
    export_options(finishing)
    finishing.add_argument("--review-mode", choices=project.MODES)
    stats = commands.add_parser("metrics", help="recompute project metrics from local records")
    stats.add_argument("--work", type=Path, required=True)
    args = parser.parse_args()
    start_time = time.perf_counter()
    work = args.work.expanduser().resolve() if args.work else None
    success = False
    try:
        if args.command == "context":
            result = context(work, args.pages)
        elif args.command == "plan":
            result = planning.plan(work, args.workers, target_pages=args.target_pages,
                                   compact=args.compact, dry_run=args.dry_run)
        elif args.command == "status":
            work = args.work.expanduser().resolve()
            try:
                result = status(work)
                result["source_warnings"] = project.source_warnings(project.settings(work))
            except (OSError, ValueError) as exc:
                print(json.dumps({
                    "project": str(work), "expected": [], "completed": [], "pending": [],
                    "issues": [{"code": "invalid-project", "message": str(exc)}], "warnings": [], "ready": False,
                }, ensure_ascii=False))
                raise SystemExit(2) from exc
        elif args.command == "metrics":
            result = metrics.summarize(work)
        else:
            result = {"start": start, "page": record_page, "finish": finish,
                      "batch": batch, "reframe": record_page, "history": record_page, "restore": record_page, "review": review}[args.command](args)
            if args.command == "start":
                work = Path(result["project"])
            if args.command in ("batch", "restore", "page"):
                auto_review(work, args, result)
        success = not (result.get("failed") or result.get("review_error"))
    except (OSError, ValueError) as exc:
        hwlib.fail(str(exc))
    finally:
        interactive = args.command == "review" and (args.open or args.serve)
        if (work and not interactive and args.command not in ("metrics", "status", "history", "context", "plan")
                and (success or args.command != "start")):
            metrics.record(work, args.command, time.perf_counter() - start_time, success)
    if interactive:
        return  # The studio has already printed the live URL, including on reuse.
    print(json.dumps(result, ensure_ascii=False))
    if result.get("failed") or result.get("review_error"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
