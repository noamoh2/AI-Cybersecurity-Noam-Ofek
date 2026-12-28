"""PrintGuard M3. Offline inference uses queue records and events only."""
import csv
import re
from pathlib import Path

JOBS = 'project_id job_id queue_min queued_version infill_pct temp_c'.split()
EVENTS = 'event_id job_id observed_min kind version actor_id role known_editor infill_pct temp_c ticket_id'.split()
FEATURES = 'edited ticket_missing version_mismatch minutes_to_edit editor_role known_editor infill_delta temp_delta'.split()
OUTPUT = ['job_id', 'decision', 'reason', 'approved_version', 'queued_version', *FEATURES, 'event_ids']
TRUTH = ['job_id', 'unauthorized', 'scenario']


def require(ok, why):
    if not ok:
        raise ValueError(why)


def read(path, fields):
    with Path(path).open(encoding='utf-8-sig', newline='') as f:
        rows = csv.DictReader(f, strict=True)
        require(sorted(rows.fieldnames or []) == sorted(fields), f'{path.name}: expected {fields}')
        data = list(rows)
        require(all(None not in r and None not in r.values() for r in data),
                f'{path.name}: wrong column count')
        return data


def write(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def identifier(value):
    return bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,60}', value))


def number(value, field, minimum=0, maximum=10**8):
    require(re.fullmatch(r'[0-9]{1,9}', value or '') and minimum <= int(value) <= maximum,
            'invalid ' + field)
    return int(value)


def settings(row):
    return number(row['infill_pct'], 'infill', 0, 100), number(row['temp_c'], 'temperature', 0, 999)


def reconstruct(job, events, visible):
    """Build a single snapshot. A version is immutable within one job."""
    cutoff = number(job['queue_min'], 'queue time')
    current = number(job['queued_version'], 'queued version', 1)
    require(identifier(job['project_id']), 'invalid project ID')
    for e in events:
        if number(e['observed_min'], 'event time') <= cutoff:
            visible.append(e)
    visible.sort(key=lambda e: (int(e['observed_min']), e['event_id']))
    approvals, edits, queued, tickets, versions = [], [], [], [], {}
    for e in visible:
        kind = e['kind']
        when = int(e['observed_min'])
        version = number(e['version'], 'version', 1)
        require(identifier(e['actor_id']), 'missing or malformed actor')
        if kind == 'link_ticket':
            require(identifier(e['ticket_id']), 'malformed ticket link')
            tickets.append((when, version))
            continue
        require(kind in ('approve', 'edit', 'queue'), 'unknown event')
        pair = settings(e)
        require(versions.setdefault(version, pair) == pair, 'conflicting settings for one version')
        if kind == 'approve':
            approvals.append((when, version))
        elif kind == 'edit':
            require(e['known_editor'] in ('0', '1') and e['role'] in ('operator', 'designer'),
                    'invalid editor context')
            edits.append((when, version, e))
        else:
            queued.append((when, version))
    require(queued == [(cutoff, current)], 'missing, duplicate or inconsistent queue entry')
    require(settings(job) == versions[current], 'queue settings disagree')
    require(approvals and approvals[0][1] == 1, 'missing initial approval')
    start = approvals[0][0]
    created = {1: start}
    last_time = start
    for when, version, _ in edits:
        require(when > last_time and version == len(created) + 1, 'ambiguous edit history')
        created[version] = when
        last_time = when
    require(current == len(created), 'missing edit or stale queued version')
    for when, v in approvals + tickets:
        require(v in created and when >= created[v], 'record precedes version')
    require(len({v for when, v in approvals if when == approvals[-1][0]}) == 1,
            'ambiguous latest sign-off')
    signed = approvals[-1][1]
    if edits:
        when, _, e = edits[-1]
        detail = (when - start, e['role'], int(e['known_editor']))
    else:
        detail = (0, 'none', 0)
    changes = [abs(x-y) for x, y in zip(versions[1], versions[current])]
    missing = bool(edits) and not any(v == current for _, v in tickets)
    values = [int(bool(edits)), int(missing), int(signed != current), *detail, *changes]
    return signed, current, dict(zip(FEATURES, values))


def decide(features):
    """Frozen M2 rule. A review is a request for a person to check the job."""
    if not features['edited']:
        return 'NO_ALERT', 'unchanged job'
    reasons = []
    if features['ticket_missing']:
        reasons.append('missing ticket')
    if features['version_mismatch']:
        reasons.append('approval mismatch')
    if reasons:
        return 'REVIEW', ' + '.join(reasons)
    return 'NO_ALERT', 'ticket and approval match'


def predict(jobs, events):
    """Reject ambiguous joins for the batch. Refer other errors per job."""
    ids = [j['job_id'] for j in jobs]
    require(ids and all(map(identifier, ids)) and len(ids) == len(set(ids)),
            'empty jobs, invalid or duplicate job ID')
    grouped = {key: [] for key in ids}
    seen = set()
    for event in events:
        eid = event['event_id']
        require(identifier(eid) and eid not in seen, 'invalid or duplicate event ID')
        require(event['job_id'] in grouped, 'event has no matching job')
        seen.add(eid)
        grouped[event['job_id']].append(event)
    rows, traces = [], {}
    for job in jobs:
        key = job['job_id']
        evidence = []
        result = {'job_id': key}
        try:
            signed, current, features = reconstruct(job, grouped[key], evidence)
            decision, reason = decide(features)
            result.update(features, approved_version=signed, queued_version=current)
        except ValueError as error:
            decision, reason = 'REFER', str(error)
        result.update(decision=decision, reason=reason,
                      event_ids='|'.join(e['event_id'] for e in evidence))
        rows.append(result)
        traces[key] = evidence
    return rows, traces


def evaluate(rows, labels):
    """Separate offline scoring. A referral is unscored and counts as a miss in end-to-end recall."""
    truth = {e['job_id']: e['unauthorized'] for e in labels}
    require(len({r['job_id'] for r in rows}) == len(rows), 'duplicate prediction ID')
    require(len(truth) == len(labels) == len(rows) and set(truth) == {r['job_id'] for r in rows}
            and set(truth.values()) <= {'0', '1'}, 'invalid truth labels or mismatched IDs')
    counts = dict.fromkeys(['TP', 'FP', 'TN', 'FN', 'refer_pos', 'refer_neg'], 0)
    outcomes = {}
    for r in rows:
        pos = truth[r['job_id']] == '1'
        if r['decision'] == 'REFER':
            outcome = 'refer_pos' if pos else 'refer_neg'
        elif r['decision'] == 'REVIEW':
            outcome = 'TP' if pos else 'FP'
        else:
            outcome = 'FN' if pos else 'TN'
        counts[outcome] += 1
        outcomes[r['job_id']] = outcome
    tp, fp, tn, fn, rp, rn = counts.values()
    scored = tp + fp + tn + fn

    def ratio(a, b):
        return round(a/b, 6) if b else None

    return dict(counts, jobs=len(rows), review_requests=tp+fp+rp+rn,
                coverage=ratio(scored, len(rows)), recall=ratio(tp, tp+fn),
                end_to_end_recall=ratio(tp, tp+fn+rp), precision=ratio(tp, tp+fp),
                fpr=ratio(fp, fp+tn), f1=ratio(2*tp, 2*tp+fp+fn),
                accuracy=ratio(tp+tn, scored)), outcomes
