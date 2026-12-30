# H1 triage assistant

The staff intake at `/staff/triage` and Quick Triage use the local FastAPI `/api/triage` endpoint. Complaint text and vital signs stay on this computer. The endpoint requires a signed-in staff session and runs the portable H1 model from `FULL_CODE/h1_triage/models/portable/`.

The app shows a suggested level, department, official red-flag codes and their primer definitions, model confidence, model reasons, and Section 8 hard-rule results. The confidence percentage describes the model output, not clinical certainty. ABSTAIN does not show a confidence score; it says **“Cannot assess. Send to nurse now.”** The backend checks output levels, departments, red-flag codes and score ranges against the allowed contract and fails closed if they are invalid. Levels 1 and 2 must route to Emergency/Casualty. Section 8 rules remain an urgency floor, and every screen states that a clinician decides. If model loading fails, the UI preserves the hard-vital safety fallback and sends other cases to nurse review.

## Data and local model

Put the organizer's synthetic files in the ignored repository `data/` directory. Training and validation require `intake_train.csv`, `train_labels.csv`, `intake_test.csv`, `departments.csv`, and `red_flag_codes.csv`. Keep all data local; never commit it or put row-level examples into public logs or UI. The unlabeled test intake is only for final prediction, never model fitting or threshold selection.

From the repository root, install `FULL_CODE/h1_triage/requirements.txt`, then run:

```powershell
python -m FULL_CODE.h1_triage.train_portable --data-dir data
```

The fixed time split trains on 2026-08-03 through 2026-08-22 and validates on 2026-08-23 through 2026-08-29. The model artifacts are written to `FULL_CODE/h1_triage/models/portable/`; candidate predictions go under `submission_candidate/`. This does not replace `submission/H1_predictions.csv`. Start the website and backend with the repository's `run-local.ps1` script. The staff API uses the local artifacts above; if they are missing or unreadable, it returns a generic unavailable response and the UI requests nurse review.

## Candidate CSV audit and limits

The separately supplied `submission.csv` had columns `visit_id,p_level,p_dept,p_flags`, 4,291 unique IDs, and all IDs matched labeled training rows. It had no IDs from the hidden test intake. Against those matched labels, its apparent level accuracy was 83.6%, strict emergency recall (explicit Level 1/2 only) was 97.6% across 164 emergencies, and department accuracy was 91.5%. These are training-overlap diagnostics, **not validation results**: its producing model and whether predictions were in-sample are unknown. It was not used as training labels, validation predictions, or a replacement submission.

The current frozen portable model, validation predictions, and 8,872-row submission are tied by the hashes in [`reports/current_run_manifest.json`](../../h1_triage/reports/current_run_manifest.json). The latest official score is **0.554419**: strict emergency recall **72.09%**, ABSTAIN-inclusive recall **82.79%**, explicit Level 1/2 precision **16.00%**, department accuracy **66.83%**, and red-flag F1 **43.47%**. Earlier 0.826308, 0.550157, and 0.570597 values describe superseded artifacts and are not current. The validation week was seen in prior reports, so this result is retrospective. The HTTP API and browser workflow remain unverified because FastAPI is not installed in this environment. No hidden test labels were read or used.

This is a synthetic-data prototype. It has no independent clinical validation. A clinician must assess each case and can override a suggestion. Missing or uncertain model output requires nurse review; never use this assistant to diagnose, admit, discharge, transfer, or delay care.
