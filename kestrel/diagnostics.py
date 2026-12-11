"""Summarize explicit Windows diagnostic snapshots; never inspect or change the host."""
import argparse
import json
import re
import sys
from pathlib import Path

MAX_BYTES = 65_536
TOKEN = re.compile(r"[A-Za-z0-9_.: -]{1,64}\Z")
CRASH_EVENTS = {("Application Error", 1000), ("Application Hang", 1002)}
STATUS = {"running", "stopped", "paused", "unknown"}
START_MODE = {"automatic", "manual", "disabled", "unknown"}


def fields(record, expected):
    if not isinstance(record, dict) or record.keys() != expected:
        raise ValueError("unexpected or missing diagnostic fields")


def token(value):
    if not isinstance(value, str) or not TOKEN.fullmatch(value):
        raise ValueError("invalid diagnostic label")
    return value


def number(value, lower, upper):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError("invalid diagnostic number")
    return value


def rows(value):
    if not isinstance(value, list) or len(value) > 100:
        raise ValueError("each section must contain at most 100 records")
    return value


def summarize(snapshot):
    fields(snapshot, {"source", "events", "services", "disks"})
    if not isinstance(snapshot["source"], str) or snapshot["source"] not in ("synthetic", "operator_snapshot"):
        raise ValueError("must declare synthetic or operator_snapshot source")
    observations, hypotheses = [], []

    def add(kind, details):
        item = {"id": f"E{len(observations) + 1}", "kind": kind, **details}
        observations.append(item)
        return item["id"]

    recent_crashes = []
    for event in rows(snapshot["events"]):
        fields(event, {"provider", "event_id", "age_minutes"})
        provider = token(event["provider"])
        event_id = number(event["event_id"], 0, 65535)
        age = number(event["age_minutes"], 0, 10080)
        evidence = add("event", {"provider": provider, "event_id": event_id, "age_minutes": age})
        if age <= 60 and (provider, event_id) in CRASH_EVENTS:
            recent_crashes.append(evidence)

    if recent_crashes:
        hypotheses.append({
            "possible_issue": "Recent application crash or hang",
            "evidence": recent_crashes,
            "limit": "Activity appeared in the last hour; the snapshot does not identify a root cause or prove which app failed.",
            "next_read_only_check": "Correlate the symptom time with the application event and check which executable was named.",
        })

    names = set()
    for service in rows(snapshot["services"]):
        fields(service, {"label", "status", "start_mode"})
        name = token(service["label"])
        state, mode = token(service["status"]), token(service["start_mode"])
        if state not in STATUS or mode not in START_MODE or name.casefold() in names:
            raise ValueError("invalid or duplicate service")
        names.add(name.casefold())
        evidence = add("service", {"label": name, "status": state, "start_mode": mode})
        if state == "stopped" and mode == "automatic":
            hypotheses.append({
                "possible_issue": "An automatically started service is stopped",
                "evidence": [evidence],
                "limit": "A stopped state can be expected for a trigger-start service; this alone does not prove failure.",
                "next_read_only_check": "Check the service's expected trigger and recent Service Control Manager events.",
            })

    labels = set()
    for disk in rows(snapshot["disks"]):
        fields(disk, {"label", "free_mib", "total_mib"})
        label = token(disk["label"])
        total = number(disk["total_mib"], 1, 2**44)
        free = number(disk["free_mib"], 0, total)
        if label.casefold() in labels:
            raise ValueError("duplicate disk")
        labels.add(label.casefold())
        evidence = add("disk", {"label": label, "free_mib": free,
                                "total_mib": total, "free_percent": round(100 * free / total, 2)})
        if free * 10 < total:
            hypotheses.append({
                "possible_issue": "Low free disk space",
                "evidence": [evidence],
                "limit": "Below the trial's 10% threshold; relevance depends on the affected application's drive and workload.",
                "next_read_only_check": "Confirm the affected app uses this volume and check current allocation and free space.",
            })

    return {
        "source": snapshot["source"],
        "observations": observations,
        "hypotheses": hypotheses,
        "status": "possible_issues" if hypotheses else "insufficient_evidence",
        "live_checks_run": 0,
        "changes_applied": 0,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        with args.snapshot.open("rb") as source:
            raw = source.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("snapshot exceeds 64 KiB")
        result = summarize(json.loads(raw))
    except (OSError, ValueError, RecursionError):
        print("Invalid snapshot. Use the documented, bounded diagnostic fields.", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
