"""Independent checks on the saved benchmark and the controlled comparison."""
import csv
import json
import math
import unittest
from pathlib import Path
from collections import Counter
from baseline import predict, evaluate, FEATURES, JOBS, EVENTS, TRUTH
from audit import annotate
from simulate import generate
from compare import cutoff, FIELDS

ROOT = Path(__file__).resolve().parent


def get(name):
    with (ROOT/name).open(encoding='utf-8') as f:
        return list(csv.DictReader(f))


class ReviewChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs = get('pilot_pairs.csv')
        cls.model = json.loads((ROOT/'pilot_model.json').read_text())
        cls.report = json.loads((ROOT/'pilot_metrics.json').read_text())

    def test_unique_case_ids(self):
        cases = set()
        for split in ('train','pilot','validation','challenge'):
            j,e,_ = generate(split)
            rows = predict(j,e)[0]
            annotate(rows,split,{})
            self.assertFalse(cases.intersection(r['case_id'] for r in rows))
            cases.update(r['case_id'] for r in rows)
        self.assertEqual(len(cases),2200)

    def test_no_automatic_mapping(self):
        self.assertTrue(all(r['mapping']=='unassigned' and r['authority']=='operator only'
                            for r in get('sample_output.csv')))

    def test_support_from_training_only(self):
        j,e,t = generate('train')
        truth = {r['job_id']:int(r['unauthorized']) for r in t}
        rows = predict(j,e)[0]
        for r in get('sample_output.csv'):
            y = [truth[v['job_id']] for v in rows if v['reason']==r['reason']]
            self.assertEqual((len(y),sum(y)),(int(r['total']),int(r['positive'])))
            self.assertTrue(float(r['low'])<=sum(y)/len(y)<=float(r['high']))

    def test_duplicate_prediction_rejected(self):
        j,e,t = generate('validation')
        result = predict(j,e)[0]
        with self.assertRaises(ValueError):
            evaluate(result+[result[0]],t)

    def test_no_label_in_features(self):
        self.assertTrue(set(FIELDS).isdisjoint({'unauthorized','job_id','rule','score','scenario','outcome'}))

    def test_equal_scores_together(self):
        self.assertEqual(cutoff([.3,.3,.9],[1,0,1],2),.3)

    def test_round_recall_up(self):
        self.assertEqual(cutoff([.9]*9+[.4,.2,.1],[1]*10+[0,1],9),.4)

    def test_no_feasible_cutoff(self):
        with self.assertRaises(ValueError):
            cutoff([.9],[1],2)

    def test_class_counts(self):
        for s in ['validation','pilot']:
            self.assertEqual(Counter(r['scenario'] for r in generate(s)[2]),
                             {'unchanged':80,'authorized':240,'unauthorized':80})

    def test_distinct_projects(self):
        keys=set()
        for part in ('train','validation','pilot','challenge'):
            j,_,_ = generate(part)
            projects={r['project_id'] for r in j}
            self.assertTrue(keys.isdisjoint(projects))
            keys.update(projects)

    def test_both_detectors_scored_same_rows(self):
        for split in self.report:
            j,e,t=generate(split)
            saved = [r for r in self.pairs if r['dataset']==split]
            self.assertEqual([r['job_id'] for r in saved],[r['job_id'] for r in j])
            self.assertEqual([r['rule'] for r in saved],[r['decision'] for r in predict(j,e)[0]])
            for method in ('rule','model'):
                rows=[dict(job_id=r['job_id'],decision=r[method]) for r in saved]
                self.assertEqual(evaluate(rows,t)[0],self.report[split][method])

    def test_contributions(self):
        for r in self.pairs:
            if r['model']=='REFER':
                self.assertEqual(r['score'],'')
                self.assertEqual(r['rule'],'REFER')
            else:
                z=self.model['intercept']+sum(float(r[k]) for k in FIELDS)
                self.assertAlmostEqual(1/(1+math.exp(-z)),float(r['score']),places=10)
                self.assertEqual(float(r['cutoff']),self.model['cutoff'])
                self.assertEqual(float(r['score'])>=float(r['cutoff']),r['model']=='REVIEW')

    def test_hard_legitimate_edits(self):
        j,e,t=generate('validation')
        rows=predict(j,e)[0]
        outcomes=evaluate(rows,t)[1]
        self.assertEqual(Counter(outcomes[r['job_id']] for r in rows if r['infill_delta']==15),
                         {'TP':10,'TN':23,'FP':6})

    def test_shift_error(self):
        case=next(r for r in self.pairs if r['job_id']=='C13J0196')
        self.assertEqual((case['rule_outcome'],case['model_outcome']),('TP','FN'))

    def test_misses_in_review(self):
        counts=Counter(r['offline_check'] for r in get('review_sample.csv'))
        self.assertEqual(counts,{'TP':10,'FP':10,'FN':3,'TN':10})
