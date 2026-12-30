# Project progress

## Local application

The web app's data adapter targets the local FastAPI service at `127.0.0.1:8000`. Vite proxies `/api` to that service and does not read `.env` files. SQLite is stored at `%LOCALAPPDATA%\ChandrapuriHospital\hospital.db`.

The browser SDK and database credentials were removed from the web package. Hosted SQL migrations and serverless handlers were removed. Historical prompt notes remain as records of earlier project decisions; they are not used by the app.

## Verification

Latest run: 2026-12-28.

- `npm run lint`: PASS.
- `npm test`: PASS, 27 files / 208 tests.
- `npm run build`: PASS, including the secret scan.
- `python -m pytest FULL_CODE/h1_triage/tests`: PASS, 38 tests.
- `python -m pytest FULL_CODE/backend`: PASS, 25 tests.
- Main staff workflows: checked in a browser with DEMO data. See `../VALIDATION_AND_RUNTIME_STATUS.md`.
- Phone tracking, driver links and ambulance trips: UNVERIFIED.
- Hosted records were not read, migrated, or changed.
