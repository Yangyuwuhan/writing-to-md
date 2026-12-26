"""Split pending pages into contiguous jobs. Only review boundaries persist."""
from itertools import groupby

import hwlib
import project
from revisions import Journal


INSTRUCTIONS = ("读取 rule_document，按每页 images 顺序实际查看原图。上一页只供判断衔接，"
                "只将最后一张转录到 output_file。若看不到所需原图请报告，不代写相邻页。")


def task(work, index, pages):
    rule = work / "work/rule/RULE.md"
    if not rule.is_file():
        raise ValueError(f"缺少转录规则 {rule}")
    return dict(rule_document=str(rule), instructions=INSTRUCTIONS,
                page_list=[project.page_context(work, index[n-1], for_model=True) for n in pages])


def ranges(pages, workers):
    """Split contiguous runs evenly without assigning gaps to any worker."""
    runs = [[p for _, p in g] for _, g in groupby(enumerate(pages), key=lambda row: row[1]-row[0])]
    parts = [1] * len(runs)
    for _ in range(len(runs), min(len(pages), workers)):
        longest = max(range(len(runs)), key=lambda i: len(runs[i])/parts[i])
        parts[longest] += 1
    for run, count in zip(runs, parts):
        size, extra = divmod(len(run), count)
        start = 0
        for i in range(count):
            end = start + size + (i < extra)
            yield run[start:end]
            start = end


def plan(work, workers, *, dry_run=False):
    if workers < 1:
        raise ValueError("--workers 须为正整数")
    index = project.page_index(work)
    items = index["pages"]
    all_pages = range(1, len(items)+1)
    incoming = project.pending_inputs(work)
    # Never overwrite pending hand-ins, even if they failed validation.
    saved = [p for p in all_pages if Journal(work, p).path.exists()]
    blocked = set(saved) | set(incoming)
    pending = [p for p in all_pages if p not in blocked]
    assignments = []
    jobs = {}
    for n, pages in enumerate(ranges(pending, workers)):
        data = task(work, items, pages)
        assignments.append(dict(worker=n % workers+1, round=n//workers+1, pages=pages, **data))
        jobs.update(dict.fromkeys(pages, n))

    # Keep old handoffs involving completed work. A new plan can replace
    # boundaries between untouched pages. Don't pair unrelated source pages.
    pairs = {tuple(pair) for pair in index["boundaries"] if blocked.intersection(pair)}
    for p in range(1, len(items)):
        if (jobs.get(p) != jobs.get(p+1)
                and items[p]["source_index"] == items[p-1]["source_index"]+1):
            pairs.add((p, p+1))
    boundaries = [list(pair) for pair in sorted(pairs)]
    if not dry_run and boundaries != index["boundaries"]:
        hwlib.write_json(work / hwlib.PROJECT_MARKER, dict(index, boundaries=boundaries))
    return dict(workers=min(workers, len(assignments)), assignments=assignments,
                boundaries=boundaries, saved=saved, incoming=incoming, pending=pending, dry_run=dry_run)
