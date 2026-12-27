"""Split pending pages into contiguous jobs. Only review boundaries persist."""
from itertools import groupby

import hwlib
import project
from revisions import Journal


DEFAULT_TARGET = 10
INSTRUCTIONS = ("先读 rule_document，再按页序查看 images。连续转录时复用刚看过的上一页原图。"
                "接手、跳页或上下文不足时，若 images 未列出所需的上一页，先补看 previous_image。"
                "上一页只用于判断衔接，只将当前页 image 转录到 output_file。缺图时报告页码。")


def task(work, index, pages):
    rule = work / "work/rule/RULE.md"
    if not rule.is_file():
        raise ValueError(f"缺少转录规则 {rule}")
    page_list = []
    for n in pages:
        item = project.page_context(work, index[n-1], for_model=True)
        # Reuse only the immediately preceding original in this task. Keep the
        # fallback path even if the agent later loses its visual context.
        if page_list and item["source_index"] == page_list[-1]["source_index"] + 1:
            item["images"] = [item["image"]]
        page_list.append(item)
    return dict(rule_document=str(rule), instructions=INSTRUCTIONS, page_list=page_list)


def ranges(pages, target):
    """Balance each pending run around a target size, independent of concurrency."""
    for _, entries in groupby(enumerate(pages), key=lambda row: row[1]-row[0]):
        run = [page for _, page in entries]
        # Round to the nearest job count, preferring fewer handoffs at a tie.
        count, remainder = divmod(len(run), target)
        count = max(1, count + (2 * remainder > target))
        size, extra = divmod(len(run), count)
        start = 0
        for i in range(count):
            end = start + size + (i < extra)
            yield run[start:end]
            start = end


def plan(work, workers, *, target_pages=DEFAULT_TARGET, compact=False, dry_run=False):
    if workers < 1:
        raise ValueError("--workers 须为正整数")
    if target_pages < 1:
        raise ValueError("--target-pages 须为正整数")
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
    for n, pages in enumerate(ranges(pending, target_pages)):
        job = dict(worker=n % workers+1, round=n//workers+1)
        if compact:
            job["pages"] = str(pages[0]) if len(pages) == 1 else f"{pages[0]}-{pages[-1]}"
        else:
            job.update(pages=pages, **task(work, items, pages))
        assignments.append(job)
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
    return dict(workers=min(workers, len(assignments)), target_pages=target_pages,
                rounds=assignments[-1]["round"] if assignments else 0, assignments=assignments,
                boundaries=boundaries, saved=saved, incoming=incoming, pending=pending, dry_run=dry_run)
