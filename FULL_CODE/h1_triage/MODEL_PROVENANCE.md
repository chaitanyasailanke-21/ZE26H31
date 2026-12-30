# H1 model provenance and reproducibility

## Current rebuilt model — 2026-12-19

The frozen portable model was fit on 15,922 labeled training rows through 2026-08-22. It produced predictions for the 5,533-row 2026-08-23 to 2026-08-29 retrospective validation window and the 8,872-row unlabeled test intake. Hidden test labels were not read. A post-fit negation-aware flag gate removes model-only current altered-sensorium labels when complaint text is negated or historical; it did not retrain or tune on validation.

- Current primary score: **0.554419**; strict recall **0.720930** (155/215); ABSTAIN-inclusive recall **0.827907** (178/215); explicit L1/L2 precision **0.159959**.
- Department accuracy: 0.668252; red-flag micro-F1: 0.434650.
- Official loader accepted 8,872 rows. Ordered test IDs match the organizer input; validation prediction/truth IDs align.
- Portable model SHA-256: `560b99249901afe66a515ac522643e660ebf3de72d951ed1b4120ada6425b515`.
- Submission SHA-256: `d0a5e3e8cf0f9a321bada4603b5cc7175d2c167f0bcf8bec6fbb2cb1bdf2c1b1`.
- Exact runtime, source, model and data hashes are in [`reports/current_run_manifest.json`](reports/current_run_manifest.json). Validation artifacts omit complaint text and vitals.
- Submission and backend inference use `predict_portable.predict_frame`; direct predictor tests pass. HTTP API and browser execution remain unverified because FastAPI is unavailable here.
- This validation is retrospective, not a fresh holdout or clinical validation. Explicit Level 1/2 precision remains low.

## What produced the committed submission

**FACT:** `git log -1 --format="%H %ad %s" --date=iso-strict -- submission/H1_predictions.csv` identifies commit `2a4f58bf7ee341d98c7d3412380741a9f4006131` (`fix: finalize H1 validation and reports`, 2026-12-14 15:38:13 +05:30) as the last commit changing the protected submission.

**FACT:** At that commit, `FULL_CODE/web/docs/H1_GROUP1_REPORT.md` records generation at 2026-12-14 14:48 with `FULL_CODE/h1_triage/honest_eval.py` and an `h1_bundle.pkl`. The training code fits the final level LightGBM model, isotonic calibration, 30 red-flag policies using TF-IDF/logistic-regression components, and a department LightGBM model, then writes predictions. This is evidence for the training code path and artifact type.

**FACT:** The fit-specific `h1_bundle.pkl` used by that run is not tracked at the submission-changing commit and is absent from the current working tree. Therefore its exact byte hash and exact historical package lock cannot be proven. A separate 59,777,849-byte `h1_bundle.pkl` exists in earlier Git history at blob `a5150154da26a3f6166f0d51deb483cba9c79132` (`ec54259^:FULL_CODE/h1_triage/models/h1_bundle.pkl`). It was used to test portable export. There is no saved checksum linking that older blob to the fit-specific bundle that generated the committed submission; do not claim they are identical.

## Why the reported scores differ

**FACT:** `reports/validation.json` reports **0.550157**, says it was generated 2026-12-15, and records command `python scripts/reproduce.py baseline-valid && python scripts/reproduce.py mine-valid` with run commit `3428e81ff9241222829d3e1792fc8753a3764321`. Its paired `reports/validation_predictions.csv` scores **0.550157** when passed to the organizer evaluator.

**FACT:** `FULL_CODE/h1_triage/reports/validation.json` reports **0.570597** on the same date range and 5,533-row validation window. The submission-changing commit's report says it came from the `honest_eval.py` run at 14:48 on Dec 14. These were different historical training/evaluation paths and prediction artifacts. Both are superseded by the current rebuilt model and saved prediction/truth pair documented above.

**FACT:** Those historical reports used different model paths and are not comparable to the current score. Use only the current score/hash pair at the top of this file; historical JSON/Markdown is retained as audit evidence.

## Historical version evidence and new rebuild pins

**FACT:** Scikit-learn estimator serialization in the older historical bundle emits the recorded estimator version **1.10.0**. The embedded LightGBM model text reports format marker `version=v4`, which is not the LightGBM package version. Python, LightGBM package, NumPy and pandas versions at that historical fit are not stored in the bundle. Their exact historical versions are **unknown**.

**MEASUREMENT:** The final run manifest records Python 3.13.17, LightGBM 4.7.0, NumPy 2.5.2, pandas 3.0.5, scikit-learn 1.9.0, and SciPy 1.18.1. A clean installation was not verified: package-index access failed in this environment. These are the versions that ran the final model, not a claim about historical artifacts.

## Portable artifact format

**FACT:** `portable_model.py` exports LightGBM model text files, JSON metadata/vocabularies/IDF/calibration/policies, and an NPZ containing numeric logistic coefficients. `load_bundle()` reads these formats and does not call pickle/joblib deserialization. `test_portable_model.py` verifies a trained test bundle round-trip. The isolated venv load check loaded the local 70-feature level model, 77-feature department model, 41,167 text features and 30 red-flag policies.

**FACT:** The current portable artifact directory was generated by the final seeded training run from the supplied synthetic training data. `load_bundle()` reads native LightGBM text, JSON and NPZ; it does not deserialize pickle/joblib. Python and model artifact files are included in the final team ZIP.

**HISTORICAL NOTE (SUPERSEDED):** A prior converted historical artifact produced a score of 0.826308, but its training provenance was unknown and that result is not valid for the current model. Use only the current retrained result and hashes at the top of this document. The earlier 80-row bundle parity measurements refer to that old artifact.
