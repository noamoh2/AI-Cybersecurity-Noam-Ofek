# PrintGuard AI | M2

**Architecture and data**  
Ofek Valdman and Noam Ohana | Group 13 | HIT

Open [the report](PrintGuard_M2_Group13.pdf) first. Page 2 shows the architecture, page 3 defines the data, page 4 describes the threat model, and pages 5 and 6 cover evaluation and reproducibility. Pages 7 and 8 explain what can be inferred at the queue and how we will compare the two detectors.

## From design to evidence

| Question | M2 design | Where to verify in M3 |
| --- | --- | --- |
| Who authorized the edit? | Pages 1, 3 and 4 separate owner intent from the approval log. | Compare J041 with J128 and J115 with J073 in the example viewer. |
| Which assets could be affected? | Pages 2, 4 and 7 cover the saved settings, approval trail and release authority. | Each decision links to the exact events visible at queue time. |
| How does a legitimate exception look? | Pages 3 and 8 include unusual revisions, delayed records and shift handovers. | Page 3 of the M3 report counts false alerts on large authorized edits and handovers. |
| Does learning improve detection? | Pages 5 and 8 specify a fixed rule, validation-only selection and a single final comparison. | See the separate pilot on M3 page 4 and the per-job comparison in pilot_pairs.csv. |
| What supports an alert? | Pages 6 and 8 specify traceability, uncertainty and a simulation-only human decision. | Inspect the rule frequency and interval in PrintGuard_Review.html or the signed model terms in pilot_pairs.csv. |
| Can we identify a technique? | Page 7 compares Enterprise T1565.001 with ICS T0836 and T0831. | The default mapping is unassigned. A log gap alone cannot establish deliberate manipulation or a device instruction. |

## Replay the sample

Unpack the archive and run the following command from the folder containing this file. Python 3.9 or later is sufficient. The script uses only the standard library and runs offline.

```sh
python check_sample.py
```

The script checks eight hand-built examples and prints the decision for each. The final line confirms all eight decisions agreed with the written rule expectations. These checks establish consistency of the sample files. They provide no estimate of model performance.

## Files and time convention

| File | Contents |
| --- | --- |
| sample/jobs.csv | One row per queue snapshot. Each job belongs to a simulated project. |
| sample/events.csv | Events visible to the operator. Times are minutes after the first approval of that job. |
| sample/truth.csv | Scenario and owner authorization. A value of 1 in unauthorized means the owner did not allow the revision. |
| sample/rule_expectations.csv | Expected review flags and intermediate checks for each example. |

The two reference files are opened after replay. Their columns are excluded from inference. Blank event fields are inapplicable to the event type. A ticket is present only when a link event for the queued version exists by the cutoff. Event and actor IDs are synthetic. A known editor has previously worked on the project.

## Reading the cases

| Job | Expected rule decision | Reason |
| --- | --- | --- |
| J041 | No alert | The ticket and approval match version 2. |
| J073 | Review | Both the linked ticket and the revised sign-off are absent. |
| J115 | Review | The owner authorized the edit. The sign-off entry is late, so the rule gives a false alarm. |
| J128 | No alert | A mistaken approval leaves the same observable features as J041. The rule misses this unauthorized edit. |
| J201 | No alert | The queued job is unchanged. |
| J238 | No alert | A new operator has a documented and approved revision. |
| J302 | Review | Version 2 has sign-off but no linked ticket. |
| J317 | Review | The ticket exists but the approved version is older. |

## Planned experiment

Generate new data for the experiment. Keep these illustrative jobs out of every partition. Use ten queued jobs per project and shuffle the planned scenario assignments within each partition using seed 13. Use separate, non-overlapping project IDs and distinct simulated editors across partitions. The class proportions below are design choices.

| Partition | Projects | Unchanged | Authorized edits | Unauthorized edits | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Training | 120 | 240 | 720 | 240 | 1,200 |
| Validation | 40 | 80 | 240 | 80 | 400 |
| Test | 40 | 80 | 240 | 80 | 400 |

For each valid job, compute the following eight inputs from the snapshot. Use the presence of a post-approval edit, missing ticket for an edited version, version mismatch, minutes from initial approval to latest edit, editor role, prior project activity, absolute change in infill in percentage points and absolute change in temperature in degrees Celsius. Use zero for elapsed time and prior activity and the role 'none' for unchanged jobs. Calculate changes from the initial approved version. Encode role as one-hot and standardize continuous inputs using training data only.

For the exploratory M3 comparison, allocate 40 **additional** projects to a 400-job pilot with the validation mix. The pilot and the separate 200-job challenge are outside the 2,000 core jobs. Keep the pilot out of training and threshold selection. The M3 pilot uses only seed 13. Treat it as development evidence, since its results can inform later design choices.

For a candidate threshold, flag scores greater than or equal to it. Minimize false positives subject to at least 90% recall and at least the rule's true-positive count on the same scorable jobs. Break ties by higher recall, then higher cutoff. Reject infeasible selections. The separate relative improvement target permits at most floor(0.8 × baseline FP) false alerts. Review workload includes referrals, so always report coverage and end-to-end recall too.

Keep the test labels sealed until the model and validation cutoff are fixed. Calculate the relative reduction in false alerts as (FP_rule - FP_model) / FP_rule when FP_rule is positive. Report the underlying counts even if the target is missed. For a zero denominator report the relative change as undefined. Each repeated seed gets a fresh, disjoint project split and the same selection procedure. Report all five runs, with seed 13 as the primary result. The separate challenge set will use the frozen primary model.

For reproducibility, retain the configuration, file checksums, dependency versions, project split manifest and event-level audit trail with the experiment. During review, keep technical referrals for invalid data separate from detector alerts. Only a human can approve, stop or defer a simulated job. Save the rationale, time and evidence references separately. The prototype has no printer interface.

## Initial generator settings

The following probabilities are simulation assumptions, chosen before training. They are not estimates from an operating print lab. Draw the owner outcome first. For edited jobs, sample the three indicators independently conditional on that outcome. Use the same settings in every primary partition.

| Visible at queue time | Authorized edit | Unauthorized edit |
| --- | ---: | ---: |
| Editor has prior project activity | 85% | 35% |
| A ticket links to the queued version | 90% | 30% |
| The revised sign-off is visible | 85% | 30% |

Set the initial approval to minute 0 and queue time to minute 20. For edited jobs, draw an integer edit minute uniformly from 1 through 16. Record visible ticket links one minute later and visible revised approvals three minutes later. A delayed record stays outside the snapshot. Choose designer or operator with equal probability. Independently draw original infill from 15%, 20%, 25% or 30% and original temperature from 205 or 210 degrees Celsius. Choose uniformly among an infill change, a temperature change or both. For each changed setting, sample a different value from the same list. These values only describe synthetic records.

To test whether the model relies too heavily on editor familiarity, include a separate challenge of 100 authorized shift handovers by new editors and 100 unauthorized revisions by familiar editors. Delay visible sign-offs for the first 20 jobs in each group until after queuing. For the next 10 in each group, omit the original approval to test manual referrals. Report referral counts and errors by group. The challenge deliberately breaks the familiarity pattern built into the main generator.
