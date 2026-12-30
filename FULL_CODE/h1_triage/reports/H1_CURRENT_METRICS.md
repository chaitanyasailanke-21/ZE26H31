# Current H1 model metrics

Generated: 2026-12-19; final inference-only safety reconciliation.
Git commit: `bde411cafe666bbace72affcf68433feb5ea23e9` (working tree dirty: true)
Training rows through 2026-08-22: 15,922; validation 2026-08-23 to 2026-08-29: 5,533 rows.
Test predictions: 8,872 rows; hidden test labels were not read.

## Validation result (official scoring implementation)

- Primary score: **0.554419**
- Safety: 0.464246; cost 4383.000 / reference 8181.000
- Strict emergency recall: **0.720930** (155/215)
- ABSTAIN-inclusive emergency recall: **0.827907** (178/215)
- Explicit Level 1/2 precision: 0.159959 (155/969)
- ABSTAIN: 276 total; 99 truly unassessable; 177 assessable referrals under the frozen training-OOF 5% expected-cost cap.
- Department accuracy: 0.668252; red-flag micro-F1: 0.434650; missed emergencies: 37.
- Baseline primary: 0.456895; strict recall: 0.525581; inclusive recall: 0.539535.

Rule update 2026-12-30: "bleeding a lot" and "lot of blood" now raise RF_SEVERE_BLEEDING. No retraining. Validation predictions were rerun and are identical, so every score above is unchanged. In the submission, OPD-J9CEFXU0 gains the flag and four rows have a new confidence value.

## Artifact identity

- Portable model SHA-256: `560b99249901afe66a515ac522643e660ebf3de72d951ed1b4120ada6425b515`
- Submission CSV SHA-256: `d0a5e3e8cf0f9a321bada4603b5cc7175d2c167f0bcf8bec6fbb2cb1bdf2c1b1`
- Validation predictions SHA-256: `0c28a6c8d4f5a42d6a03957497310039c257217898dfd85c552014e7b52950f2`
- Single-intake local predictor timing: median 532.62 ms, p95 561.63 ms over 21 warmed calls, including portable bundle loading; excludes HTTP/browser overhead. The run manifest also records faster batch timing where the bundle is loaded once.
- Re-score the saved validation pair with: `python -m FULL_CODE.h1_triage.official_evaluate --submission FULL_CODE/h1_triage/reports/validation_predictions.csv --truth FULL_CODE/h1_triage/reports/validation_truth.csv --out <score.json>`

## Limits

Synthetic data only; retrospective time split, not a fresh holdout or clinical validation. Hidden test labels are unavailable. API/browser execution remains unverified.
