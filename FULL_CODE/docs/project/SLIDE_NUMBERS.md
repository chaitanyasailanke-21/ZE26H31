# H1 numbers for slides

Use values from [`reports/RESULTS_TABLE.md`](../reports/RESULTS_TABLE.md) and [`reports/validation.json`](../reports/validation.json).

- Validation: 5,533 synthetic visits; 215 emergencies; 2026-08-23 to 2026-08-29 (retrospective split).
- Primary score: 0.554419; safety: 0.464246.
- Emergency recall: 82.79% counting nurse referrals (ABSTAIN); 72.09% explicit Level 1/2 only.
- Department accuracy: 66.83%; red-flag F1: 43.46%.
- Explicit Level 1/2 precision: 16.00%; 969 calls (17.51%; 140 per 800 visits).
- ABSTAIN: 276 (4.99%; 40 per 800); 99 truly unassessable.
- Combined Level 1/2 plus ABSTAIN: 1245 (22.50%; 180 per 800).
- Cost: missed emergencies 740; under-triage 678; over-triage 2728; ABSTAIN 237.

**Limits:** synthetic data, simplified primer, low explicit-call precision, retrospective validation, no clinical validation. Not for clinical use.
