"""M2 simulation design. Each split uses a separate deterministic random stream."""
from random import Random

PARTITIONS = {'train': ('R', 120), 'validation': ('V', 40), 'test': ('T', 40), 'challenge': ('C', 20), 'pilot': ('P', 40)}


def plan(seed):
    return [dict(project_id=f'{prefix}{seed}P{i:03}', partition=split, jobs=10)
            for split, (prefix, n) in PARTITIONS.items() if split != 'pilot' for i in range(n)]


def generate(split, seed=13):
    if split == 'test':
        raise ValueError('Final test set reserved for M6')
    rng = Random(f'PrintGuard-v1-{seed}-{split}')
    prefix, n = PARTITIONS[split]
    prefix += str(seed)
    stress = split == 'challenge'
    scenarios = ['authorized'] * 100 + ['unauthorized'] * 100 if stress else (
        ['unchanged'] * (2*n) + ['authorized'] * (6*n) + ['unauthorized'] * (2*n))
    rng.shuffle(scenarios)
    jobs, events, labels = [], [], []
    by_class = {k: 0 for k in set(scenarios)}
    fills = [15, 20, 25, 30]
    for i, case in enumerate(scenarios):
        key, project = f'{prefix}J{i:04}', f'{prefix}P{i//10:03}'
        pos = case == 'unauthorized'
        index = by_class[case]
        by_class[case] += 1
        labels.append(dict(job_id=key, unauthorized=int(pos), scenario=case))
        fill, temp = rng.choice(fills), rng.choice([205, 210])
        version = 1
        sequence = 0

        def event(minute, kind, role, known='', ticket=''):
            nonlocal sequence
            sequence += 1
            link = kind == 'link_ticket'
            events.append(dict(event_id=f'{key}-E{sequence}', job_id=key, observed_min=str(minute),
                               kind=kind, version=str(version), actor_id=f'{key}A{sequence}',
                               role=role, known_editor=str(known), infill_pct='' if link else str(fill),
                               temp_c='' if link else str(temp), ticket_id=ticket))

        if not (stress and 20 <= index < 30):
            event(0, 'approve', 'reviewer')
        if case != 'unchanged':
            version = 2
            minute = rng.randint(1, 16)
            change = rng.choice(['fill', 'temp', 'both'])
            if change != 'temp':
                fill = rng.choice([v for v in fills if v != fill])
            if change != 'fill':
                temp = 415 - temp
            known = pos if stress else rng.random() < (0.35 if pos else 0.85)
            event(minute, 'edit', rng.choice(['designer', 'operator']), int(known))
            if rng.random() < (0.30 if pos else 0.90):
                event(minute + 1, 'link_ticket', 'coordinator', ticket='TK' + key)
            if stress and index < 20:
                event(24, 'approve', 'reviewer')
            elif rng.random() < (0.30 if pos else 0.85):
                event(minute + 3, 'approve', 'reviewer')
        event(20, 'queue', 'system')
        jobs.append(dict(project_id=project, job_id=key, queue_min='20', queued_version=str(version),
                         infill_pct=str(fill), temp_c=str(temp)))
    for row in labels:
        row['unauthorized'] = str(row['unauthorized'])
    return jobs, events, labels
