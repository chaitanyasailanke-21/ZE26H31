# H1 validation results

These figures match [`reports/RESULTS_TABLE.md`](../reports/RESULTS_TABLE.md), [`reports/validation.json`](../reports/validation.json), and the Metrics page data.

Emergency recall is **82.79% counting nurse referrals (ABSTAIN)** and **72.09% counting only explicit Level 1 or 2 calls** (178/215 and 155/215).

| Measure | Current result |
|---|---:|
| Primary score | 0.554419 |
| Normalised safety | 0.464246 |
| Department accuracy | 66.83% |
| Red-flag micro-F1 | 43.46% |
| Explicit Level 1/2 precision | 16.00% |
| Explicit Level 1/2 workload | 969 (17.51%; about 140 per 800 visits) |
| ABSTAIN workload | 276 (4.99%; about 40 per 800 visits) |
| ABSTAIN sent for assessable cases | 177 (3.20%; about 26 per 800 visits) |
| Combined workload | 1245 (22.50%; about 180 per 800 visits) |
| Truly unassessable cases | 99 |
| True emergencies below Level 2 | 37; 23 additional emergencies were referred by ABSTAIN |
| Cost: missed / under / over / ABSTAIN | 740 / 678 / 2728 / 237 |

## Retrospective language groups

These are descriptive results from the already examined validation week; they were not used to choose changes. Recall below is ABSTAIN-inclusive, matching the saved `validation.json` group metric.

| Complaint style | Visits | Emergencies | Emergency recall |
|---|---:|---:|---:|
| English | 2,980 | 93 | 83.87% |
| Hinglish | 2,290 | 107 | 84.11% |
| Devanagari | 263 | 15 | 66.67% |

The report has no separate `Other`, misspelling, transliteration, or complaint-type breakdown. Devanagari has a small emergency sample. Do not treat these figures as a fresh or independent estimate.

## Limits

Data are synthetic and the validation window is retrospective. ABSTAIN-inclusive recall counts nurse referrals, so it is higher than strict recall. Explicit-call precision remains low and over-triage is substantial. No clinical validation; small subgroup estimates are uncertain. A clinician must make every care decision. Not for clinical use.
