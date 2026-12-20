"""Local counters. Store a small file per invocation so concurrent submissions cannot clobber each other."""
from datetime import datetime
from uuid import uuid4
import sys

import hwlib
import project
from revisions import now


def summarize(work):
    config = project.settings(work)
    events = [project.read(f) for f in (work / "metrics/events").glob("*.json")]
    attempts = first = rejected = revisions = adjusted = 0
    for directory in (work / "history").glob("page-*"):
        success = [project.read(f) for f in directory.glob("v*/meta.json")]
        failure = [project.read(f) for f in directory.glob("rejected/*/meta.json")]
        if not failure and not success:
            continue
        attempts += 1
        first += int(bool(success) and (not failure or min(x["at"] for x in success) < min(x["at"] for x in failure)))
        rejected += len(failure)
        revisions += max(0, len(success) - 1)
        adjusted += sum(x["event"] == "reframe" for x in success)
    report, _, questions = project.inspect(work)
    elapsed = datetime.fromisoformat(now()) - datetime.fromisoformat(config["started_at"])
    result = dict(attempted_pages=attempts, first_accepted=first,
                  first_success_rate=first / attempts if attempts else None,
                  accepted_pages=len(report["completed"]), revisions=revisions,
                  rejected_submissions=rejected, reframes=adjusted,
                  json_bytes=sum(f.stat().st_size for f in (work / "transcripts").glob("*.doc.json")),
                  doubts=len(questions), flow_invocations=len(events),
                  flow_seconds=round(sum(e["seconds"] for e in events), 4),
                  project_elapsed_seconds=round(elapsed.total_seconds(), 3))
    note = work / "final/note.md"
    if note.is_file():
        result.update(markdown_bytes=note.stat().st_size,
                      final_bytes=sum(f.stat().st_size for f in note.parent.rglob("*") if f.is_file()))
    hwlib.write_json(work / "metrics/summary.json", result)
    return result


def record(work, command, duration, ok):
    if not (work / hwlib.PROJECT_MARKER).is_file():
        return
    try:
        project.settings(work)
        event = dict(command=command, at=now(), seconds=round(duration, 6), success=ok)
        hwlib.write_json(work / "metrics/events" / (uuid4().hex + ".json"), event)
        if command == "finish" and ok:
            summarize(work)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"warning: 无法记录项目统计 {exc}", file=sys.stderr)
