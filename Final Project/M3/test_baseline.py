import json
import tempfile
import unittest
from pathlib import Path

from baseline import EVENTS, FEATURES, JOBS, TRUTH, evaluate, predict, read
from run import ROOT, replay
from simulate import generate, plan


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.jobs = read(ROOT/'jobs.csv', JOBS)
        self.events = read(ROOT/'events.csv', EVENTS)
        self.truth = read(ROOT/'truth.csv', TRUTH)

    def result(self, key):
        return next(r for r in predict(self.jobs, self.events)[0] if r['job_id'] == key)

    def test_unchanged(self):
        self.assertEqual(self.result('J201')['decision'], 'NO_ALERT')

    def test_both_reasons(self):
        r = self.result('J073')
        self.assertEqual((r['decision'],r['ticket_missing'],r['version_mismatch']), ('REVIEW',1,1))
        self.assertEqual(r['event_ids'], 'J073-E1|J073-E2|J073-E3')

    def test_ticket_only(self):
        self.assertEqual(self.result('J302')['reason'], 'missing ticket')

    def test_mismatch_only(self):
        self.assertEqual(self.result('J317')['reason'], 'approval mismatch')

    def test_old_ticket(self):
        self.events[2]['version'] = '1'
        self.assertEqual(self.result('J041')['reason'], 'missing ticket')

    def test_wrong_version(self):
        self.events[1]['version'] = '4'
        self.assertEqual(self.result('J041')['decision'], 'REFER')

    def test_unordered_input(self):
        rows = predict(self.jobs, self.events)
        self.assertEqual(rows, predict(self.jobs, self.events[::-1]))

    def test_future_approval(self):
        self.events[3]['observed_min'] = '21'
        r = self.result('J041')
        self.assertEqual(r['reason'], 'approval mismatch')
        self.assertNotIn('J041-E4', r['event_ids'])

    def test_cutoff_inclusive(self):
        self.events[3]['observed_min'] = '20'
        self.assertEqual(self.result('J041')['decision'], 'NO_ALERT')

    def test_conflicting_version(self):
        self.events[3]['infill_pct'] = '24'
        self.assertEqual(self.result('J041')['decision'], 'REFER')

    def test_no_original(self):
        del self.events[0]
        self.assertEqual(self.result('J041')['reason'], 'missing initial approval')

    def test_non_numeric(self):
        self.events[1]['observed_min'] = 'yesterday'
        self.assertEqual(self.result('J041')['decision'], 'REFER')
        self.assertEqual(self.result('J073')['decision'], 'REVIEW')

    def test_repeated_event(self):
        with self.assertRaises(ValueError):
            predict(self.jobs, self.events + self.events[:1])

    def test_duplicate_job(self):
        with self.assertRaises(ValueError):
            predict(self.jobs + self.jobs[:1], self.events)

    def test_unknown_job(self):
        self.events[0]['job_id'] = 'J999'
        with self.assertRaises(ValueError):
            predict(self.jobs, self.events)

    def test_missing_queue(self):
        del self.events[4]
        self.assertEqual(self.result('J041')['decision'], 'REFER')

    def test_identical_features_opposite_truth(self):
        a, b = self.result('J041'), self.result('J128')
        self.assertEqual([a[k] for k in FEATURES], [b[k] for k in FEATURES])
        self.assertNotEqual(self.truth[0]['unauthorized'],self.truth[3]['unauthorized'])

    def test_sample_outcomes(self):
        metrics, outcomes = evaluate(predict(self.jobs, self.events)[0], self.truth)
        self.assertEqual([metrics[k] for k in ('TP','FP','TN','FN')], [3,1,3,1])
        self.assertEqual((outcomes['J115'], outcomes['J128']), ('FP','FN'))

    def test_inference_without_answers(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            for name in ['events.csv','jobs.csv']:
                (dest/name).write_bytes((ROOT/name).read_bytes())
            rows = replay(dest, dest/'out')[0]
            for record, original in zip(rows,predict(self.jobs, self.events)[0]):
                self.assertEqual({k: record[k] for k in original},original)
                self.assertIsNone(record['rate'])
                self.assertEqual(record['authority'],'operator only')
            self.assertFalse((dest/'out/metrics.json').exists())

    def test_zero_denominator(self):
        row = self.result('J201')
        stats, _ = evaluate([row], [self.truth[4]])
        self.assertIsNone(stats['recall'])
        self.assertIsNone(stats['precision'])

    def test_deleted_label(self):
        with self.assertRaises(ValueError):
            evaluate(predict(self.jobs, self.events)[0], self.truth[:-1])

    def test_features_and_label_files_separate(self):
        fields = set(JOBS + EVENTS + FEATURES)
        self.assertFalse(fields.intersection(['scenario','unauthorized','expected_flag']))

    def test_project_boundaries(self):
        projects = plan(13)
        self.assertEqual(len({p['project_id'] for p in projects}), 220)
        self.assertEqual(sum(p['jobs'] for p in projects if p['partition']=='test'),400)
        seen = set()
        for split in ('train', 'validation','challenge'):
            jobs, events, _ = generate(split)
            self.assertEqual({j['project_id'] for j in jobs},
                             {p['project_id'] for p in projects if p['partition']==split})
            actors = {e['actor_id'] for e in events}
            self.assertTrue(actors.isdisjoint(seen))
            seen.update(actors)

    def test_test_set_reserved(self):
        with self.assertRaises(ValueError):
            generate('test')

    def test_repeatability(self):
        self.assertEqual(generate('validation'),generate('validation'))
        self.assertNotEqual(generate('validation'),generate('validation',14))

    def test_challenge(self):
        jobs, events, labels = generate('challenge')
        rows, traces = predict(jobs, events)
        self.assertTrue(all(int(e['observed_min']) <= 20 for log in traces.values() for e in log))
        self.assertEqual(sum(r['decision']=='REFER' for r in rows),20)
        metrics, _ = evaluate(rows, labels)
        self.assertEqual(metrics['coverage'],.90)
        self.assertEqual(metrics['end_to_end_recall'],metrics['TP']/100)

    def test_reference_validation(self):
        jobs, events, labels = generate('validation')
        metrics, _ = evaluate(predict(jobs, events)[0], labels)
        expected = json.loads((ROOT/'expected_summary.json').read_text())['Validation']
        self.assertEqual(metrics, expected)


if __name__ == '__main__':
    unittest.main()
