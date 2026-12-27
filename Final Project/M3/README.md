# PrintGuard AI | M3 working baseline

**Ofek Valdman and Noam Ohana · Group 13 · HIT**

[Read the two-page report](PrintGuard_M3_Group13.pdf) · [Inspect the eight sample decisions](sample_output.csv) · [Compare validation runs](validation_runs.csv)

A job approved at 25% infill reaches the queue at 15%. Which edit should an operator investigate? This offline prototype reconstructs the approval trail at queue time and applies the fixed rule from M2. It uses synthetic data only and cannot send instructions to a printer.

## Quick start

Extract the ZIP first or open the M3 directory in a local copy of the repository. Use Python 3.10 or later. We ran the checks on CPython 3.12.16. All Python imports are from the standard library. No package downloads, accounts or GPU are needed.

For a quick visual inspection, open **PrintGuard_Review.html** locally in a browser with JavaScript enabled. Select **Validation**, filter by **False alarms** and open **V13J0024**. Switch to **Missed edits** and select **V13J0007**. The event history explains why the rule treated these jobs differently.

To regenerate everything, open a terminal in this folder and run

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

For a custom dataset, point `--input` at a folder containing jobs.csv and events.csv. To evaluate predictions, optionally pass `--truth path/to/truth.csv` and a fresh output directory. The custom mode produces decision and evidence files. The full demo also builds the interactive viewer.

## Reproduction checks

The main run generates separate training and validation projects, repeats validation with seeds 14 through 17, and exercises a separate challenge set. Check the following against the bundled reference files.

| Generated file | Reference or use |
| --- | --- |
| output/sample/decisions.csv | [sample_output.csv](sample_output.csv) for all eight example jobs |
| output/summary.json | [expected_summary.json](expected_summary.json) for examples, validation and challenge |
| output/seeds.csv | [validation_runs.csv](validation_runs.csv) for the five validation runs |
| output/validation/ | Input logs, decisions, event evidence, offline outcomes and metrics for the primary run |
| output/projects.csv | Disjoint project assignments. Only IDs are allocated for the final test partition. |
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

The primary validation run produced 145 alerts. The next comparison will use these same validation jobs to select an AI cutoff. The target on this split is at least 77 detections and at most 54 false alerts. The 400 final test jobs remain ungenerated. No AI model has been fitted in M3.
