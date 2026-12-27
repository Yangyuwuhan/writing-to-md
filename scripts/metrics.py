"""Derive counts from page state. Raw submissions and event logs require --debug."""
from datetime import datetime
from uuid import uuid4
import sys

import hwlib
from bundle import release_paths
import project
from revisions import Journal, now


def summarize(work):
    config = project.settings(work)
    debug = config["debug"]
    report, _, questions = project.inspect(work)
    root = work / "work/metrics"
    attempts = first = rejected = revisions = adjusted = 0
    for number in report["expected"]:
        journal = Journal(work, number)
        versions = journal.versions()
        revisions += max(0, len(versions)-1)
        if not debug:
            continue
        success = [journal.read(n)[1] for n in versions]
        failure = [project.read(f) for f in (journal.root / "rejected").glob("*.json")]
        if success or failure:
            attempts += 1
        if success and (not failure or success[0]["at"] < min(x["at"] for x in failure)):
            first += 1
        rejected += len(failure)
        adjusted += sum(x["event"] == "reframe" for x in success)
    elapsed = datetime.fromisoformat(now()) - datetime.fromisoformat(config["started_at"])
    result = dict(debug=debug, accepted_pages=len(report["completed"]), revisions=revisions,
                  json_bytes=sum(f.stat().st_size for f in (work / hwlib.DIRS["transcripts"]).glob("*.doc.json")),
                  doubts=len(questions), project_elapsed_seconds=round(elapsed.total_seconds(), 3))
    manifest = work / "work/manifest.json"
    if manifest.is_file():
        folder, note = release_paths(work, project.read(manifest))
        if note.is_file():
            result.update(markdown_bytes=note.stat().st_size,
                          final_bytes=sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()))
    if debug:
        events = [project.read(f) for f in (root / "events").glob("*.json")]
        result.update(attempted_pages=attempts, first_accepted=first, rejected_submissions=rejected,
                      first_success_rate=first / attempts if attempts else None, reframes=adjusted,
                      flow_invocations=len(events), flow_seconds=round(sum(e["seconds"] for e in events), 4))
        hwlib.write_json(root / "summary.json", result)
    return result


def record(work, command, duration, ok):
    if not (work / hwlib.PROJECT_MARKER).is_file():
        return
    try:
        if not project.settings(work).get("debug"):
            return
        event = dict(command=command, at=now(), seconds=round(duration, 6), success=ok)
        hwlib.write_json(work / "work/metrics/events" / (uuid4().hex + ".json"), event)
        if command == "finish" and ok:
            summarize(work)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"warning: 无法记录项目统计 {exc}", file=sys.stderr)
