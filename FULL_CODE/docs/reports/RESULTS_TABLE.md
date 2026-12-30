# Current validation results

- Date: 2026-12-19
- Training window: 2026-08-03 to 2026-08-22; validation: 2026-08-23 to 2026-08-29 (5,533 synthetic visits; 215 emergencies).
- Portable model SHA-256: `560b99249901afe66a515ac522643e660ebf3de72d951ed1b4120ada6425b515`
- Submission SHA-256: `d0a5e3e8cf0f9a321bada4603b5cc7175d2c167f0bcf8bec6fbb2cb1bdf2c1b1`
- Reproduce the official score from the saved ID/label/output-only files: `python -m FULL_CODE.h1_triage.official_evaluate --submission FULL_CODE/h1_triage/reports/validation_predictions.csv --truth FULL_CODE/h1_triage/reports/validation_truth.csv --out <score.json>`.
- The final inference-only negation gate was scored once. No model retraining or validation-based tuning was done.

| Metric | Current model | Same-period baseline |
|---|---:|---:|
| Primary score | 0.554419 | 0.456895 |
| Safety component | 0.464246 | 0.416208 |
| Emergency recall (ABSTAIN-inclusive) | 0.827907 | 0.539535 |
| Strict emergency recall (explicit Level 1/2 only) | 0.720930 | 0.525581 |
| Explicit Level 1/2 precision | 0.159959 | 0.567839 |
| Department accuracy | 0.668252 | 0.643909 |
| Red-flag micro-F1 | 0.434650 | 0.348718 |
| Missed-emergency cost | 740.000 | 1980.000 |
| Under-triage cost | 678.000 | 1342.000 |
| Over-triage cost | 2728.000 | 1454.000 |
| ABSTAIN cost | 237.000 | 0.000 |
| Level 1/2 calls | 969 | 199 |
| ABSTAIN calls | 276 | 73 |
| Truly unassessable cases | 99 | 99 |

Workload: explicit Level 1/2 = 17.51% (969; 140 per 800 visits); ABSTAIN = 4.99% (276; 40 per 800); combined = 22.50% (1245; 180 per 800).

Strict recall improved over the baseline, but explicit-call precision remains low (16.0%), showing substantial over-triage. This is a retrospective validation result, not a fresh holdout or clinical validation.

## Historical result (superseded)



- Date: 2026-12-15
- Git commit: `3428e81ff9241222829d3e1792fc8753a3764321`
- Command: `python scripts/reproduce.py baseline-valid && python scripts/reproduce.py mine-valid`
- Validation: 2026-08-23 to 2026-08-29 (5533 rows)
- Scorer: organizer-supplied `FULL_CODE/h1_triage/official_evaluate.py`.

| Metric | Mine | Baseline |
|---|---:|---:|
| Primary score | 0.5502 | 0.4569 |
| Safety component | 0.4196 | 0.4162 |
| Emergency recall (ABSTAIN-inclusive scorer component) | 0.8465 | 0.5395 |
| Department accuracy | 0.6806 | 0.6439 |
| Red-flag micro-F1 | 0.6105 | 0.3487 |
| Missed emergency cost | 660.0000 | 1980.0000 |
| Under-triage cost | 534.0000 | 1342.0000 |
| Over-triage cost | 2176.0000 | 1454.0000 |
| ABSTAIN cost | 1378.5000 | 0.0000 |
| Level 1 or 2 calls | 617 | 199 |
| ABSTAIN calls | 1055 | 73 |
| Truly unassessable cases | 99 | 99 |
| Strict emergency recall (Level 1 or 2 only) | 0.3116 | 0.5256 |
| ABSTAIN-inclusive emergency recall | 0.8465 | 0.5395 |
| Precision of explicit Level 1 or 2 calls | 0.1086 | 0.5678 |

Cost weights follow the official evaluator. Results are descriptive of this split and are not clinical validation.
