"""Run from any directory using Python 3.10+ and the standard library."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from baseline import JOBS, EVENTS, OUTPUT, TRUTH, evaluate, predict, read, require, write
from simulate import generate, plan
from audit import annotate, reference, sample_cases

ROOT = Path(__file__).resolve().parent


def dump(path, obj):
    path.write_bytes((json.dumps(obj, indent=2, sort_keys=True) + '\n').encode())


def save_inputs(folder, data):
    for name, rows, keys in zip(('jobs', 'events', 'truth'), data, (JOBS, EVENTS, TRUTH)):
        write(folder / (name+'.csv'), rows, keys)


def replay(folder, target, truth_path=None, rates=None):
    jobs, events = read(folder/'jobs.csv', JOBS), read(folder/'events.csv', EVENTS)
    rows, traces = predict(jobs, events)
    tag = target.name if rates else 'custom-' + hashlib.sha256((folder/'jobs.csv').read_bytes() + (folder/'events.csv').read_bytes()).hexdigest()[:12]
    annotate(rows, tag, rates or {})
    write(target/'decisions.csv', rows, OUTPUT + ['case_id','mapping','authority','positive','total','rate','low','high'])
    dump(target/'evidence.json', traces)
    if truth_path is None:
        return rows, traces, None, {}
    stats, outcomes = evaluate(rows, read(truth_path, TRUTH))
    dump(target/'metrics.json', stats)
    write(target/'outcomes.csv', [dict(job_id=k, outcome=v) for k, v in outcomes.items()],
          ['job_id', 'outcome'])
    return rows, traces, stats, outcomes


def report(out, examples):
    page = (ROOT/'viewer.html').read_text(encoding='utf-8')
    data = json.dumps(examples, separators=(',', ':')).replace('<', r'\u003c')
    (out/'review.html').write_bytes(page.replace('/*DATA*/null', data).encode())


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    write(out/'projects.csv', plan(13), ['project_id', 'partition', 'jobs'])
    save_inputs(out/'train', generate('train'))
    rates = reference(out/'train')
    dump(out/'support.json',rates)
    runs = []
    for seed in range(13, 18):
        folder = out/('validation' if seed == 13 else f'validation_{seed}')
        save_inputs(folder, generate('validation', seed))
        rows, traces, stats, outcomes = replay(folder, folder, folder/'truth.csv', rates)
        runs.append(dict(seed=seed, **stats))
        if seed == 13:
            validation = [rows, traces, stats, outcomes]
    write(out/'seeds.csv', runs, list(runs[0]))
    stress = out/'challenge'
    save_inputs(stress, generate('challenge'))
    challenge = replay(stress, stress, stress/'truth.csv',rates)
    sample = replay(ROOT, out/'sample', ROOT/'truth.csv', rates)
    fields = ['job_id','edited','ticket_missing','version_mismatch','expected_flag']
    expected = {r['job_id']: r for r in read(ROOT/'rule_expectations.csv', fields)}
    require(len(expected) == len(sample[0]) == 8, 'expected eight example jobs')
    for row in sample[0]:
        ref = expected[row['job_id']]
        require(all(str(row[k]) == ref[k] for k in fields[1:4]) and
                int(row['decision'] == 'REVIEW') == int(ref['expected_flag']),
                'M2 example mismatch ' + row['job_id'])
    groups = {'Examples': sample, 'Validation': validation, 'Challenge': challenge}
    sample_cases(out, validation)
    report(out, groups)
    summary = {name: group[2] for name, group in groups.items()}
    dump(out/'summary.json', summary)
    for group, stats in summary.items():
        print(group, '|', stats['jobs'], 'jobs | TP FP TN FN', *(stats[x] for x in ('TP','FP','TN','FN')),
              '| referrals', stats['refer_neg']+stats['refer_pos'])
    print('All 8 M2 expectations matched. Open review.html in the output folder.')
    records = {}
    for path in sorted(out.rglob('*')):
        if path.is_file() and path.name != 'manifest.json':
            records[path.relative_to(out).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    dump(out/'manifest.json', records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, help='New or empty output folder')
    parser.add_argument('--input', type=Path, help='Directory with jobs.csv and events.csv')
    parser.add_argument('--truth', type=Path, help='Optional separate offline labels for custom data')
    args = parser.parse_args()
    if args.truth and not args.input:
        parser.error('--truth requires --input')
    out = args.out or ROOT/('custom_output' if args.input else 'output')
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        parser.error('Output already exists. Use --out with a new folder name to preserve earlier runs.')
    try:
        if args.input:
            rows, _, stats, _ = replay(args.input, out, args.truth)
            print(len(rows), 'jobs written to', out/'decisions.csv')
            if stats:
                print(stats)
        else:
            run(out)
    except (OSError, ValueError, csv.Error, KeyError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
