# Known limits

- The local API requires FastAPI and SQLAlchemy. The setup script installs the backend requirements on first run.
- SQLite is stored on one Windows computer at `%LOCALAPPDATA%\ChandrapuriHospital\hospital.db`; it is not shared with phones or other computers.
- Existing hosted records are not copied, read, or changed by this app.
- Ambulance location requires a device that can reach the local API. The current loopback configuration does not support a phone connecting over the network.
- Map tiles may need internet. Local road routes and live traffic are not configured; the app does not show a fabricated road route.
- Main browser workflows were checked on one Windows computer on 2026-12-28 with DEMO data. Ambulance trips, driver links, phone access and other browsers were not checked.
- **The app and the submission can differ for the same visit.** ABSTAIN is limited to 5% of a batch. One visit scored alone has no ABSTAIN allowance, so only unassessable intakes ABSTAIN in the app; other uncertain visits get a level.
  - Scoring all 8,872 test visits as one batch reproduced every level, department and red flag in the submission.
  - Scoring 900 test visits one at a time through the app's predictor gave a different level for 32 and a different department for 46.
  - Treat every live suggestion as pending until a nurse reviews it.
- This is a synthetic-data prototype, not for clinical use. A clinician decides.
