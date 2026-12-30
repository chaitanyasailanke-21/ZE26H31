# Demo checklist

All names and example visits shown in the demo must be synthetic and marked **DEMO**. Never enter real patient information. This is advisory software, not a clinical service; a clinician makes every decision.

## Before presenting

1. Start from a clean browser session, sign in with the owner-provisioned demo staff account, and confirm no real patient data is loaded.
2. Set browser zoom to **100%** and use a desktop viewport wide enough to show the staff navigation and content together.
3. Do not show a hosted connection, notification, or cross-device update as verified unless you have just checked it in that environment.
4. Keep [`DEMO_CASES.md`](DEMO_CASES.md) open as the record of the current web engine's observed outputs and known mismatches.

## Suggested click path

Run this flow only after the local API and browser checks pass. The staff page calls `/api/triage`, which calls the canonical `predict_portable.predict_payload` path. If the model name/status is missing, stop and label the result as fallback; do not call it model-backed.

1. Sign in with the local synthetic Nurse account and open **Triage**.
2. Enter a synthetic adult with complaint `severe difficulty breathing` and SpO₂ 84. Show the returned model name, red flag, and visible Section 8 rule floor. Do not claim a clinical diagnosis.
3. Start another intake with a blank complaint and only one usable vital. Show **“Cannot assess. Send to nurse now.”** and explain that this is nurse referral, not an explicit Level 1/2 prediction.
4. For a synthetic saved visit, choose **Override Level**, enter a brief clinical reason, and save. Open the audit log and confirm the old level, new level, decision, and reason were recorded before claiming the workflow passed.
5. Open **Queue** and verify the saved visit appears. Open **Metrics** and show strict Level 1/2 recall beside ABSTAIN-inclusive recall, workload, and limits.
6. Optional: submit `/arriving` with DEMO details, then choose **Arrived** on Triage. The visit appears as **Nurse review**, and it cannot be signed off until a nurse assigns a level with **Override Level**.
7. Optional: hold and confirm a bed, complete the visit, then choose the bed again when it is clean. Show **Alerts** and the **Waiting display**.
8. Keep all inputs marked DEMO. The saved `DEMO_CASES.md` table describes the rules-only adapter and is not a substitute for observing these model/API results.

## Failure drills

- Use only the synthetic inputs documented in `DEMO_CASES.md`; compare actual output with that report and call out mismatches instead of explaining them away.
- Show the BP 0 and Fahrenheit 96 warnings, and the single-vital blank-complaint abstention case.
- If the UI crashes, shows a result inconsistent with the Section 8 floor, or fails to display the clinician advisory, stop the clinical-flow demonstration and show the recorded limitations instead.
- If the displayed model identifier is missing, distinguish the offline fallback from model inference and do not claim model-backed parity.
- Do not claim the override is durable until its audit event is visible after refresh.
- Do not demonstrate driver location, ambulance maps, or live arrival tracking in this build; those flows remain unverified.
- If login, database, queue, or bed data fails, do not retry against real data. Stop and use screenshots or the documented synthetic outputs.

## Close

State that the H1 validation is retrospective and does not establish clinical safety. The app must not be used for patient care.
