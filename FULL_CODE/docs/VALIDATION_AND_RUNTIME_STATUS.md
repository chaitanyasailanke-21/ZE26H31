# Validation and runtime status

## Current model and submission

- Synthetic split: training through 2026-08-22; validation 2026-08-23 to 2026-08-29 (5,533 rows, 215 emergencies); test intake 8,872 rows, labels unread.
- Current official validation score: **0.554419**. Strict recall: **72.09%**; ABSTAIN-inclusive recall: **82.79%**; explicit Level 1/2 precision: **16.00%**.
- Safety 0.464246; department accuracy 0.668252; red-flag micro-F1 0.434650; missed emergencies 37.
- ABSTAIN: 276 total (99 truly unassessable; 177 assessable referrals under the frozen training-OOF 5% expected-cost cap). The Section 7 count matches 99 labeled unassessable cases.
- Official loader and exact ordered-ID comparison pass for 8,872 test visits. Validation prediction/truth IDs align for 5,533 visits. Model and submission hashes are in `FULL_CODE/h1_triage/reports/current_run_manifest.json`.
- Current score JSON is synchronized to the web Metrics page and docs.

## Prediction path and safeguards

- Submission and backend prediction use `FULL_CODE/h1_triage/predict_portable.py` with `FULL_CODE/h1_triage/models/portable/`.
- OOF text vocabularies are fit inside training folds; hidden test intake is prediction-only.
- Direct synthetic checks pass for severe breathing, pesticide ingestion, unconsciousness, pregnancy danger signs/bleeding, active seizure, major bleeding, critical oxygen and unassessable intake. Negated/historical unconsciousness does not receive a current altered-sensorium flag.
- Strict recall is above baseline; explicit-call precision remains low and over-triage is substantial.

## Checks

- Run on 2026-12-28. Model and safety suite (`FULL_CODE/h1_triage/tests`): 38 passed. Backend API suite (`FULL_CODE/backend`): 25 passed, including the vital-boundary and multilingual emergency cases.
- Web: 27 files / 208 tests passed; TypeScript lint passed; production build passed; secret scan passed.
- Direct portable predictor safety checks passed. 
- Browser run on 2026-12-28 with DEMO data and a temporary database: pre-arrival, intake, review and override, queue and doctor count, bed hold to cleaning, outgoing transfer, exit log, alerts, waiting display and analytics. Six pages were checked at 320 px wide. Ambulance trips, driver links and phone access were not checked.
- The official evaluator re-scored the saved validation predictions/truth in the current Python environment and reproduced 0.554419 (37 emergencies below Level 2; 276 ABSTAIN). This is not a clean-environment inference reproduction.
- Batch parity: scoring all 8,872 test visits together reproduced every level, department and red flag in `submission/H1_predictions.csv`. Scoring visits one at a time does not, because the 5% ABSTAIN cap applies to a batch; see `project/KNOWN_LIMITS.md`.

## Runtime and package

Direct single-intake portable inference measured 532.62 ms median / 561.63 ms p95 across 21 warmed calls, including model bundle loading. Batch inference timing is recorded separately in the run manifest. Neither number includes the HTTP or browser path. The previously inspected `M1887_H1_FINAL6.zip` is no longer present in the workspace, so the exact packaged model cannot be checked or reproduced now. Repackage from the current tree before upload.
