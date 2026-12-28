"""Optional controlled development experiment. No access to M6 jobs."""
from pathlib import Path
import argparse
import hashlib
import math
import platform
import sys

from baseline import predict, evaluate, read, write, JOBS, EVENTS, TRUTH, require
from run import save_inputs, dump
from simulate import generate

FIELDS = ['edited','ticket_missing','version_mismatch','minutes_to_edit','known_editor',
          'infill_delta','temp_delta','role_designer','role_operator','role_none']


def vector(r):
    return [r[k] for k in FIELDS[:7]] + [int(r['editor_role'] == role)
                                          for role in ('designer','operator','none')]


def load_batch(folder, split):
    save_inputs(folder, generate(split, 13))
    jobs = read(folder/'jobs.csv', JOBS)
    events = read(folder/'events.csv', EVENTS)
    rows, _ = predict(jobs, events)
    labels = read(folder/'truth.csv', TRUTH)
    require(len(rows) == len({r['job_id'] for r in labels}) == len(labels), 'ID mismatch')
    return rows, labels, {j['project_id'] for j in jobs}, {e['actor_id'] for e in events}


def cutoff(scores, targets, baseline_hits):
    """Minimize FP subject to both sensitivity floors. Preserve exact ties."""
    require(len(scores) == len(targets) and len(scores) > 0, 'empty or unequal arrays')
    needed = max((9*sum(targets)+9)//10, baseline_hits)
    candidates = []
    for t in sorted(set(scores)):
        tp = sum(x >= t and y == 1 for x,y in zip(scores, targets))
        fp = sum(x >= t and y == 0 for x,y in zip(scores, targets))
        if tp >= needed:
            candidates.append((fp, -tp, -t))
    require(candidates, 'no feasible threshold')
    return -min(candidates)[2]


def run_pilot(out):
    import sklearn
    from sklearn.metrics import average_precision_score
    import numpy as np
    import scipy
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    if out.exists() and any(out.iterdir()):
        raise ValueError('choose a new or empty --out directory')
    projects, actors, ids = set(), set(), set()

    def batch(name):
        rows, labels, p, a = load_batch(out/name, name)
        keys = {r['job_id'] for r in rows}
        require(projects.isdisjoint(p) and actors.isdisjoint(a) and ids.isdisjoint(keys),
                'entity leakage between partitions')
        projects.update(p)
        actors.update(a)
        ids.update(keys)
        return rows, labels

    train, y = batch('train')
    by_id = {r['job_id']:int(r['unauthorized']) for r in y}
    X = np.asarray([vector(r) for r in train], dtype=float)
    numeric = [3,5,6]
    scaler = StandardScaler()
    X[:,numeric] = scaler.fit_transform(X[:,numeric])
    model = LogisticRegression(C=1.0, solver='lbfgs', max_iter=2000, tol=1e-10)
    model.fit(X,[by_id[r['job_id']] for r in train])
    require(model.n_iter_[0] < model.max_iter, 'optimizer did not converge')

    def score(rows):
        selected = [r for r in rows if r['decision'] != 'REFER']
        x = np.asarray([vector(r) for r in selected], dtype=float)
        x[:,numeric] = scaler.transform(x[:,numeric])
        probs = model.predict_proba(x)[:,1]
        result = {}
        for r,v,prob in zip(selected,x,probs):
            parts = dict(zip(FIELDS, (v*model.coef_[0]).tolist()))
            z = model.intercept_[0]+sum(parts.values())
            require(abs(float(prob)-1/(1+math.exp(-z))) < 1e-10,'explanation mismatch')
            result[r['job_id']] = (float(prob),parts)
        return result

    val = batch('validation')
    val_scores = score(val[0])
    yv = {r['job_id']:int(r['unauthorized']) for r in val[1]}
    threshold = cutoff([s[0] for s in val_scores.values()], [yv[k] for k in val_scores],
                       evaluate(*val)[0]['TP'])
    # Freeze before generating either evaluation batch.
    dump(out/'model.json', dict(features=FIELDS, weights=model.coef_[0].tolist(),
         intercept=float(model.intercept_[0]), cutoff=threshold, numeric_indices=numeric,
         mean=scaler.mean_.tolist(), scale=scaler.scale_.tolist(), python=platform.python_version(),
         sklearn=sklearn.__version__, numpy=np.__version__, scipy=scipy.__version__))
    patterns = {tuple(vector(r)) for r in train}
    summary, cases = {}, []
    for name in ('validation','pilot','challenge'):
        rows, labels = val if name=='validation' else batch(name)
        scores = val_scores if name=='validation' else score(rows)
        ai, paired = [], []
        for r in rows:
            key = r['job_id']
            info = dict(dataset=name, job_id=key, rule=r['decision'], rule_reason=r['reason'],
                        event_ids=r['event_ids'], cutoff=threshold)
            info['seen_pattern'] = int(tuple(vector(r)) in patterns) if key in scores else ''
            if key in scores:
                prob, parts = scores[key]
                decision = 'REVIEW' if prob >= threshold else 'NO_ALERT'
                top = sorted(parts, key=lambda k: -abs(parts[k]))[:2]
                info.update(score=prob, top_terms=' | '.join(f'{k} {parts[k]:+.4f}' for k in top),
                            **parts)
            else:
                decision = 'REFER'
            ai.append(dict(job_id=key,decision=decision))
            paired.append(dict(info, model=decision))
        base, br = evaluate(rows, labels)
        alt, ar = evaluate(ai, labels)
        outcomes = {r['job_id']:int(r['unauthorized']) for r in labels}
        for entry in paired:
            k = entry['job_id']
            entry.update(rule_outcome=br[k], model_outcome=ar[k],
                         rule_tier=sum(x in entry['rule_reason'] for x in ('missing ticket','approval mismatch')) if k in scores else '')
        cases.extend(paired)
        brier = sum((v[0]-outcomes[k])**2 for k,v in scores.items())/len(scores)
        # Exploratory ranking comparison. Break ties by job ID for the fixed-size queue.
        risk = {k:v[0] for k,v in scores.items()}
        tier = {r['job_id']: r['ticket_missing'] + r['version_mismatch']
                for r in rows if r['job_id'] in scores}
        def rank(values):
            order = sorted(values, key=lambda k: (-values[k], k))
            count = len(order)//10
            ap = average_precision_score([outcomes[k] for k in order], [values[k] for k in order])
            return dict(budget=count, hits=sum(outcomes[k] for k in order[:count]),
                        average_precision=round(float(ap),6))
        unseen = [r for r in paired if r['seen_pattern']==0]
        def subgroup(col):
            return {k:sum(r[col]==k for r in unseen) for k in ('TP','FP','TN','FN')}
        summary[name] = dict(unseen_rule=subgroup('rule_outcome'), unseen_model=subgroup('model_outcome'),rule=base, model=alt, brier=round(brier,6),
            rank_rule=rank(tier), rank_model=rank(risk),
            recovered=sum(br[k]=='FN' and ar[k]=='TP' for k in br),
            lost=sum(br[k]=='TP' and ar[k]=='FN' for k in br),
            avoided=sum(br[k]=='FP' and ar[k]=='TN' for k in br),
            added=sum(br[k]=='TN' and ar[k]=='FP' for k in br),
            fp_reduction=round(1-alt['FP']/base['FP'],6) if base['FP'] else None)
        print(name, 'rule', base['TP'], base['FP'], 'model',alt['TP'],alt['FP'],
              'scored',len(scores),'Brier',round(brier,4))
    write(out/'paired.csv', cases, list(cases[0]))
    dump(out/'comparison.json',summary)
    dump(out/'checksums.json',{p.relative_to(out).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in sorted(out.rglob('*')) if p.is_file()})
    print('Frozen threshold',threshold)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=Path(__file__).resolve().parent/'pilot_run')
    try:
        run_pilot(parser.parse_args().out)
    except ImportError:
        sys.exit('Install the optional dependencies from requirements-pilot.txt.')
