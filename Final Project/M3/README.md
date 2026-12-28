# PrintGuard AI | M3 working baseline

**Ofek Valdman and Noam Ohana · Group 13 · HIT**

[Read the four-page report](PrintGuard_M3_Group13.pdf) · [Inspect the eight sample decisions](sample_output.csv) · [Compare validation runs](validation_runs.csv)

A job approved at 25% infill reaches the queue at 15%. Which edit should an operator investigate? This offline prototype reconstructs the approval trail at queue time and applies the fixed rule from M2. It uses synthetic data only and cannot send instructions to a printer.

## Quick start

Extract the ZIP first or open the M3 directory in a local copy of the repository. Use Python 3.10 or later. We ran the checks on CPython 3.12.16. The rule, viewer and 42 tests use the standard library and bundled data. Only the optional model refit needs extra packages.

For a quick visual inspection, open **PrintGuard_Review.html** locally in a browser with JavaScript enabled. In **Examples**, open **J073**. Read the three events and the two missing records. Enter a reason, then choose **Approve**, **Stop** or **Defer**. Only the operator can make this simulated decision. Export the JSON before closing or reloading the page. A later decision appends to the session log. The export records the case, action, rationale, timestamp, event references and whether labels have been revealed.

For a blind review, leave **Show offline labels** off and use the search box to find jobs in **Validation**. After recording the decisions, show the labels to inspect **V13J0024** (false alarm) and **V13J0007** (missed edit). The HTML includes the answer key for offline evaluation. Hiding labels is a presentation aid, with no access control. The [audit sample](review_sample.csv) includes the first ten job IDs from each of TP, FP and TN and all three misses. This deliberately skewed selection helps review errors. Use the full set for performance estimates.

To regenerate the rule outputs, open a terminal in this folder and run

```sh
python run.py
python -m unittest -v
```

Use `py -3` on Windows or `python3` on Linux if required. Open `output/review.html` after the run. The viewer template is `viewer.html`. The populated copy is self-contained. To preserve earlier results, the program requires a new or empty output folder. For a second run, use `python run.py --out second_run`.

## What the rule sees

1. Join `jobs.csv` to `events.csv` by job ID. Require one queue entry, consistent settings within each version and an initial approval for version 1. Sort events by observation minute. The cutoff is inclusive.
2. Compute the eight fields specified in M2. The rule uses only the edit, missing-ticket and version-mismatch indicators. It returns **REVIEW** if an edit follows approval and either the queued version lacks a ticket or the latest approval points elsewhere. Otherwise it returns **NO_ALERT**.
3. For an unreliable job history, return **REFER** with a reason. These cases go to manual review separately. An ambiguous file schema, repeated IDs or orphan events stop the batch because the join cannot be trusted.
4. Save predictions before loading owner authorization from `truth.csv`. Compare against `rule_expectations.csv` only for the eight examples. All automated checks refer to expected behavior of the rule, including its mistakes.

No score establishes intent. An operator should confirm the change with the owner before assigning the M2 threat mapping. A job with matching records can still be unauthorized.

### Input contract

| Input | Meaning |
| --- | --- |
| jobs.csv | One queued job per row. Project ID groups related jobs. Settings use infill percentage and degrees Celsius. |
| events.csv | Unique event ID, job ID, nonnegative observation minute, kind, version and actor details. Kinds are approve, edit, link_ticket and queue. Minutes are relative to initial approval. |
| truth.csv | Optional offline labels. A value of 1 means the owner did not authorize the change. |
| rule_expectations.csv | Independent M2 examples used only to check that behavior stayed consistent. |

Use the bundled CSV headers. Versions begin at 1 and increase by one per edit. Edits use distinct minutes, a designer or operator role and a binary prior-activity indicator. A linked ticket names the version it covers. Blanks in the examples represent fields that do not apply to that event.

To run only the detector on the supplied inputs, use

```sh
python run.py --input . --out replay
```

For a custom dataset, point `--input` at a folder containing jobs.csv and events.csv. To evaluate predictions, optionally pass `--truth path/to/truth.csv` and a fresh output directory. Custom runs produce decision and evidence files with their own case IDs. They omit the training frequencies because a user-supplied population may differ from the simulation. The full demo also builds the interactive viewer.

## Reproduction checks

The main run generates separate training and validation projects, repeats validation with seeds 14 through 17, and exercises a separate challenge set. Check the following against the bundled reference files.

| Generated file | Reference or use |
| --- | --- |
| output/sample/decisions.csv | [sample_output.csv](sample_output.csv) for all eight example jobs |
| output/summary.json | [expected_summary.json](expected_summary.json) for examples, validation and challenge |
| output/seeds.csv | [validation_runs.csv](validation_runs.csv) for the five validation runs |
| output/validation/ | Input logs, decisions, event evidence, offline outcomes and metrics for the primary run |
| output/projects.csv | Disjoint project assignments. Only IDs are allocated for the final test partition. |
| output/support.json | Counts and 95% Wilson intervals by rule reason using the 1,200 seed-13 training jobs |
| output/audit_sample.csv | [review_sample.csv](review_sample.csv) for the 33 validation cases |
| output/review.html | Standalone viewer with 608 cases from examples, validation and challenge |
| output/manifest.json | SHA-256 checksums of generated files, excluding the manifest itself |

The test suite exercises both alert reasons, event order, late and conflicting evidence, identical features with opposite labels, missing data, referrals, disjoint partitions, deterministic output and the primary metrics. The source files are `baseline.py` for inference and evaluation, `simulate.py` for synthetic inputs and `run.py` for orchestration.

## Results and limits

| Dataset | Jobs | TP | FP | TN | FN | Referred | Recall on scored jobs | End-to-end recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| M2 examples | 8 | 3 | 1 | 3 | 1 | 0 | 75% | 75% |
| Validation, seed 13 | 400 | 77 | 68 | 252 | 3 | 0 | 96.25% | 96.25% |
| Shift and missing-record challenge | 200 | 81 | 38 | 52 | 9 | 20 | 90% | 81% |

The confusion matrix covers scored jobs only. End-to-end recall counts unscored unauthorized jobs as missed. Coverage is the fraction of all jobs that received a rule decision. Total review workload includes both alerts and referrals. Undefined rates are saved as JSON null.

The eight examples include one false alarm (J115) and one missed edit (J128). J128 has the same observable features as an authorized job, J041. No classifier limited to these fields can separate that pair reliably.

The generator implements the M2 scenario mix. Each validation set contains 80 unchanged jobs, 240 authorized edits and 80 unauthorized edits. We draw editor familiarity, ticket presence and sign-off availability with probabilities of 85%, 90% and 85% for authorized edits and 35%, 30% and 30% for unauthorized edits. These are simulation assumptions. Real-world performance remains unknown. Challenge jobs reverse the familiarity pattern and include late approvals and missing initial records.

The rule made 145 validation alerts. Of the 29 authorized edits with a 15-point infill change, it flagged six. In the challenge, 100 authorized handovers yielded 52 passes, 38 alerts and 10 referrals. On the 100 unauthorized revisions by familiar editors, the rule caught 81, missed nine and referred ten.

### Confidence and attribution

The rule is deterministic. For J073 the operator sees that 121 of 131 training jobs with both documentation gaps were unauthorized (92.37%, descriptive 95% Wilson interval 86.52–95.80%). The rate describes that simulated group. It cannot prove intent in an individual case. The interval ignores within-project dependence and uncertainty in the generator assumptions. Technical referrals have no score.

The queue provides no evidence of a device receiving a command. M2 page 7 considers ATT&CK for ICS T0836 and T0831 and explains why this evidence is insufficient. Enterprise T1565.001 also needs independent support for a deliberate stored change. All automatic mappings remain unassigned.

## Optional controlled pilot

[Paired decisions](pilot_pairs.csv) · [Fitted coefficients and cutoff](pilot_model.json) · [Counts and ranking](pilot_metrics.json)

In a separate virtual environment with CPython 3.12, run the following commands to refit the exploratory model. The reference outputs were generated with the versions in [requirements-pilot.txt](requirements-pilot.txt).

```sh
python -m pip install -r requirements-pilot.txt
python compare.py
```

Compare `pilot_run/model.json`, `paired.csv` and `comparison.json` against the three references above. Each partition also includes raw jobs, events and owner labels. File hashes are written to `pilot_run/checksums.json`. Use a fresh folder for a repeat, e.g. `python compare.py --out repeat_pilot`. Tiny differences in floating-point output are possible across platforms.

**Selection.** Fit L2 logistic regression with C = 1 on 1,200 training jobs, using one-hot roles and training-only scaling for elapsed time and the two setting changes. Use every distinct validation score as an inclusive threshold. The required TP count is the larger of 90% of positives rounded up and the rule's TP count. Minimize FP, then maximize TP, then choose the highest cutoff. Freeze the full-precision cutoff (about 0.151611) before generating the separate pilot. Both methods see identical snapshots and refer the same incomplete histories. The program rejects overlapping projects, actors or jobs.

| Seed 13 | Scored / total | TP rule → model | FP rule → model | Max FP for 20% reduction | Requests incl. referrals |
| --- | ---: | ---: | ---: | ---: | ---: |
| Validation, threshold selection | 400 / 400 | 77 → 77 | 68 → 68 | 54 | 145 → 145 |
| Additional pilot | 400 / 400 | 73 → 73 | 55 → 55 | 44 | 128 → 128 |
| Shift challenge | 180 / 200 | 81 → 80 | 38 → 38 | 30 | 139 → 138 |

**Finding.** The pilot reached 91.25% recall with identical decisions and a 0% reduction in false alarms. The 20% goal remains unmet. Under shift the model lost one detection and avoided zero false alerts. The pilot uses one seed. The five validation runs above describe the rule only. The 400 final test jobs are reserved for M6 and have never been generated by this pipeline.

**Inspect a miss.** Filter the paired CSV for C13J0196. The contribution columns from edited through role_none are signed terms in log-odds units. Add them to the intercept and apply the logistic function to recover the score. The missing ticket raised the log-odds while familiarity reduced them. The score of 0.149594 fell just below the threshold. The model missed the edit. Its Brier score (mean squared probability error, lower is better) rose from 0.065 on the pilot to 0.281 on the challenge. Scores are estimates under synthetic conditions.

**Repeated inputs.** Project separation still allows identical feature vectors because the simulator uses a small range of settings. The seen_pattern flag checks exact training-vector matches, including the role. On the 111 pilot jobs with unseen vectors, both methods caught 49 of 52 positives with 29 false alerts. Similar histories may still recur. Independent operational data would be needed to estimate performance outside this generator.

**Exploratory ranking.** Compare the number of documentation gaps with the continuous model score, excluding referrals. Average precision rose from 0.677 to 0.832 on the pilot. At a budget of 10% of scored jobs, ties broken by job ID, both found 35 positives in the first 40. On the challenge, average precision fell from 0.769 to 0.671 and the top 18 yielded 14 versus 13 positives. These observations support testing queue order further in M4. They do not establish a workload saving.
