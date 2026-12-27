"""Check the eight M2 examples with Python's standard library."""
import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent / "sample"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_csv(name):
    with (DATA / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def unique(rows, field):
    result = {row[field]: row for row in rows}
    require(len(result) == len(rows) and all(result), f"Invalid or duplicate {field}")
    return result


def replay(job, all_events):
    """Only use rows observed by the queue time. Outcomes are unavailable here."""
    key = job["job_id"]
    cutoff = int(job["queue_min"])
    events = sorted(
        (e for e in all_events if e["job_id"] == key and int(e["observed_min"]) <= cutoff),
        key=lambda e: int(e["observed_min"])
    )
    approvals = [e for e in events if e["kind"] == "approve"]
    queue = [e for e in events if e["kind"] == "queue"]
    require(approvals and len(queue) == 1, f"{key} needs an approval and one queue event")
    final = queue[0]
    version = job["queued_version"]
    require(final["version"] == version and int(final["observed_min"]) == cutoff,
            f"{key} queue mismatch")
    settings = {}
    for e in events:
        if e["kind"] in {"edit", "approve", "queue"}:
            pair = (int(e["infill_pct"]), int(e["temp_c"]))
            require(settings.setdefault(e["version"], pair) == pair,
                    f"{key} conflicting settings for a single version")
    require(settings[version] == (int(job["infill_pct"]), int(job["temp_c"])),
            f"{key} job settings differ from queue")
    original = approvals[0]
    edits = [e for e in events if e["kind"] == "edit"
             and int(e["observed_min"]) > int(original["observed_min"])]
    edited = bool(edits)
    require((edits[-1] if edited else original)["version"] == version,
            f"{key} incomplete version history")
    linked = any(e["kind"] == "link_ticket" and e["version"] == version
                 and e["ticket_id"] for e in events)
    missing = edited and not linked
    mismatch = approvals[-1]["version"] != version
    flag = edited and (missing or mismatch)
    rule = tuple(map(int, (edited, missing, mismatch, flag)))
    minutes = int(edits[-1]["observed_min"]) - int(original["observed_min"]) if edited else 0
    role = edits[-1]["role"] if edited else "none"
    known = int(edits[-1]["known_editor"]) if edited else 0
    deltas = tuple(abs(a - b) for a, b in zip(settings[version], settings[original["version"]]))
    features = rule[:3] + (minutes, role, known) + deltas
    return rule, features


def main():
    jobs = unique(read_csv("jobs.csv"), "job_id")
    events = read_csv("events.csv")
    unique(events, "event_id")
    require(len(jobs) == 8 and {e["job_id"] for e in events} == set(jobs), "Job ID mismatch")
    outputs = {key: replay(job, events) for key, job in jobs.items()}

    # Open the reference files only after all eight decisions are complete.
    expected = unique(read_csv("rule_expectations.csv"), "job_id")
    truth = unique(read_csv("truth.csv"), "job_id")
    require(jobs.keys() == expected.keys() == truth.keys(), "Reference ID mismatch")
    for key, (rule, _) in outputs.items():
        fields = ("edited", "ticket_missing", "version_mismatch", "expected_flag")
        require(rule == tuple(int(expected[key][k]) for k in fields), f"{key} rule mismatch")
        require(truth[key]["unauthorized"] in {"0", "1"}, f"{key} invalid label")
        print(key, "REVIEW" if rule[-1] else "NO ALERT", "|", truth[key]["scenario"])
    require(outputs["J041"][1] == outputs["J128"][1], "Paired example differs")
    require(truth["J041"]["unauthorized"] != truth["J128"]["unauthorized"], "Check labels")
    print("All 8 rule checks passed. J041 and J128 have identical inputs and opposite labels.")


if __name__ == "__main__":
    main()
