# H1 OPD Triage Assistant

**Competition entry:** ZENITH '26 — HLT / 26 (Healthcare)
**Data pack:** H1 synthetic triage pack supplied for this task (the pack identifies TalentAP Mega Hackathon 2026 as its generator)
**Institution:** Chandrapuri District Hospital *(fictional demo institution)*  
**Task:** Predict 5-level triage severity + ABSTAIN for OPD patient intake data

---

## Problem Summary

Given patient vitals, chief complaint (multilingual), demographics, and arrival metadata,
predict the triage level (1–5 or ABSTAIN) that minimises under-triage of emergency cases.

| Scoring component | Weight |
|---|---|
| Safety (no under-triage) | 60% |
| Emergency recall (Levels 1–2 not missed) | 20% |
| Department accuracy | 10% |
| Red-flag F1 | 10% |

**Critical asymmetry:** Under-triaging a true emergency costs **20×** more than over-triaging.  
**ABSTAIN** on a true emergency costs **0** (safe, clinician will re-assess).

---

## Architecture

```
h1_triage/
├── utils/
│   ├── vitals.py           Hard-coded Section 8 vital escalation rules
│   ├── text_features.py    Multilingual complaint parser (EN / Hinglish / Hindi / Telugu)
│   └── red_flags.py        30 red-flag code detectors (RFC-01 … RFC-30)
├── models/
│   ├── rules_engine.py     Deterministic triage floor + department routing
│   └── ml_model.py         LightGBM gradient-boosting model (XGBoost / sklearn fallback)
├── train.py                CLI training script
├── predict.py              CLI prediction / submission script
├── notebook/
│   └── H1_analysis.ipynb   Jupyter analysis notebook
└── README.md               ← this file
```

### Pipeline Execution Order

```
Vitals → sanitise() → hard-coded escalation rules (Section 8)
                            ↓
Complaint text → extract_text() → evaluate_red_flags()
                            ↓
              rules_evaluate() → deterministic level FLOOR
                            ↓ (this is a hard escalation floor)
              calibrated probabilities → expected-cost action (respect floor)
                            ↓
              Output: triage_level, department, red_flag_codes
```

### Section 8 authority

The supplied `data/triage_primer.md` is the clinical rubric and the sole source for Section 8 thresholds. The complete table is shown in the web app Rules page; this README intentionally does not duplicate thresholds. A Section 8 result is a hard floor: a model decision may increase urgency but cannot reduce it. The Python Section 8 implementation is unchanged.

---

## Data Files (place in `data/`)

| File | Description |
|------|-------------|
| `intake_train.csv` | 21,455 labelled patient records |
| `train_labels.csv` | Ground-truth triage levels |
| `intake_test.csv` | 8,872 unlabelled test records |
| `arrival_log.csv` | Prior-visit lookup (optional) |
| `departments.csv` | Department reference (optional) |
| `red_flag_codes.csv` | Official red-flag code list |

**Data directory is git-ignored. Never commit patient data.**

---

## Reproducible training and portable artifacts

The historical `h1_bundle.pkl` was removed from the working tree. Its serialized estimators record scikit-learn **1.10.0**. The embedded LightGBM model format identifies major format `v4`, but does not record the LightGBM package version; Python, NumPy and pandas versions are also absent. Do not claim exact provenance for those missing values. `requirements.txt` pins the rebuild/export runtime going forward. Exports use native LightGBM text, JSON metadata/vocabulary/calibration/policies, and NPZ numeric coefficients. Portable inference does not deserialize pickle.

Use Python **3.13.17** with the exact packages in `requirements.txt`:

```bash
python -m venv .venv-h1
# Windows PowerShell: .\.venv-h1\Scripts\Activate.ps1
# macOS/Linux: source .venv-h1/bin/activate
python -m pip install --upgrade pip
python -m pip install -r FULL_CODE/h1_triage/requirements.txt
python -m FULL_CODE.h1_triage.train_portable --data-dir data
```

Training fits on labeled rows through 2026-08-22, scores the fixed 2026-08-23 to 2026-08-29 validation interval once, and writes portable artifacts under `FULL_CODE/h1_triage/models/portable/`. Test predictions go to `submission_candidate/H1_predictions_candidate.csv`; the tracked submission is unchanged by default. To intentionally replace it after review, set `$env:H1_WRITE_SUBMISSION='1'` before running the command. Training is CPU intensive. The test intake is prediction-only; hidden test labels are never read.

The current run is documented in [`reports/H1_CURRENT_METRICS.md`](reports/H1_CURRENT_METRICS.md). Its model, source, scorer, data, submission and ordered-ID hashes are in [`reports/current_run_manifest.json`](reports/current_run_manifest.json), while its validation predictions and truth are retained without complaints or vitals for independent scoring. This validation interval appeared in prior reports, so the result is retrospective rather than a fresh untouched holdout.

To run the artifact loader and generate another candidate without retraining:

```bash
python -m FULL_CODE.h1_triage.tools.preflight
python -m FULL_CODE.h1_triage.predict_portable --input data/intake_test.csv --out submission_candidate/H1_predictions_candidate.csv
```

The current demo API and test submission use `predict_portable.predict_frame` and the same portable model directory. The official loader accepted the current 8,872-row submission, whose visit IDs match the organizer test input in order. See `MODEL_PROVENANCE.md` for the distinction between this current rebuild and historical artifacts.

---

## Web Interface

The web app lives in FULL_CODE/web/ and its current triage route is /staff/triage. Setup, workflows, security limits and hosting instructions are in the root README.md and FULL_CODE/web/docs/.

The local website integration, model response display, data placement and validation caveats are documented in [`../web/docs/H1_TRIAGE_INTEGRATION.md`](../web/docs/H1_TRIAGE_INTEGRATION.md).

---

## Important Notices

> **Advisory only.** All outputs are suggestions for qualified clinical staff. No AI output
> should autonomously admit, discharge, transfer, or delay patient care.

> **Team ID:** Insert your registered hackathon team ID in `--team-id` before submitting.
> The placeholder `TEAM_PLACEHOLDER` will be rejected by the evaluation system.
