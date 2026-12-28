"""Derive descriptive reference rates without changing rule decisions."""
from collections import Counter
from math import sqrt
from baseline import predict, require, write, read, JOBS, EVENTS, TRUTH


def reference(train):
    rows, _ = predict(read(train/'jobs.csv', JOBS), read(train/'events.csv', EVENTS))
    truth = {r['job_id']:int(r['unauthorized']) for r in read(train/'truth.csv', TRUTH)}
    require(len(rows) == len(truth) == 1200, 'training pool incomplete')
    groups = Counter(r['reason'] for r in rows if r['decision'] != 'REFER')
    positives = Counter(r['reason'] for r in rows if truth[r['job_id']])
    result = {}
    for reason, n in groups.items():
        k = positives[reason]
        p, z = k/n, 1.96
        mid, div = p+z*z/(2*n), 1+z*z/n
        half = z*sqrt((p*(1-p)+z*z/(4*n))/n)
        result[reason] = dict(positive=k, total=n, rate=round(p,6),
                              low=max(0,round((mid-half)/div,6)), high=min(1,round((mid+half)/div,6)))
    return result


def annotate(rows, tag, rates):
    for r in rows:
        r['case_id'] = tag + '-' + r['job_id']
        r['mapping'] = 'unassigned'
        r['authority'] = 'operator only'
        if r['decision'] != 'REFER' and r['reason'] in rates:
            r.update(rates[r['reason']])
        else:
            r.update(dict.fromkeys(['positive','total','rate','low','high'],None))


def sample_cases(out, group):
    rows, _, _, outcomes = group
    review = []
    for kind in ('TP','FP','FN','TN'):
        subset = [r for r in rows if outcomes[r['job_id']] == kind]
        for r in sorted(subset, key=lambda r:r['job_id'])[:10]:
            review.append(dict(case_id=r['case_id'], decision=r['decision'], reason=r['reason'],
                               event_ids=r['event_ids'], offline_check=kind))
    write(out/'audit_sample.csv',review,list(review[0]))
