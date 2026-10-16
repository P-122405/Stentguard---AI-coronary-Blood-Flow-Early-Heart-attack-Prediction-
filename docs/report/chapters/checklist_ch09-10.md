# Checklist: Chapters 9 and 10, abstract and front matter

Each number used in Chapters 9 and 10, the abstract and the front matter, with its source. Counts that changed during this work are marked **updated**.

## Test counts

| Number | Value | Source |
|---|---|---|
| Backend, simulation and ML tests (pytest) | 1,707 passed, 2 warnings, 308 s | Full pytest run, 2026-10-14 |
| Python test total by area | 171; 386; 304; 794; 50; 2 = 1,707 | Table 7.1 (updated from 1,694; backend 781 → 794) |
| Frontend tests (Vitest) | 399 passed in 27 test files | `npm test`, 2026-10-14 (updated from 395 in 26 files) |
| Production build | Completed, exit code 0 | `npm run build`, 2026-10-14 |

## Dataset and model

| Number | Value | Source |
|---|---|---|
| Simulation runs | 280 | Recorded manifest, experiment exp_0.1.0_medium_seed20260823 |
| Feature windows | 2,758 | Manifest feature_rows; split counts below sum to it |
| Unique cases | 240 | Manifest unique_cases |
| Case split (train/val/test) | 167 / 37 / 36 | Manifest split_case_counts |
| Window split (train/val/test) | 1,938 / 433 / 387 | Recorded metrics split_counts |
| Model features | 17 | Count of MODEL_FEATURE_COLUMNS in the ML loader |
| Severity classes | 4 (healthy, mild, moderate, severe) | Recorded metrics class_labels |
| Random Forest validation macro-F1 | 0.860 (0.8597) | Recorded metrics, candidates_val_metrics; Table 8.1 |
| Test accuracy | 0.9225 | Recorded metrics final_test_metrics; Table 8.2 |
| Test macro-F1 | 0.9242 | Recorded metrics final_test_metrics; Table 8.2 |
| Healthy windows predicted as mild | 21 of 96 | Test confusion matrix in recorded metrics |
| Mild windows predicted as healthy | 9 of 104 | Test confusion matrix in recorded metrics |
| Moderate and severe classification | no errors (93 and 94 correct) | Test confusion matrix in recorded metrics |
| Logistic regression validation macro-F1 | 0.573 | Recorded metrics; Table 8.1 |

## Monitoring, Patient B and Patient E

| Number | Value | Source |
|---|---|---|
| Patient B residual narrowing | 12 % | Monitoring page, Patient B, and Chapter 8 |
| Patient B pressure-drop ratio | 1.10 | Chapter 8 (Patient B paragraph) |
| Patient B classifier output | healthy, 0.68 confidence | Monitoring page, Patient B |
| Thresholds | 1.08 (healthy limit) and 3.25 (deviating limit) | Chapter 5 and the comparison code, synthetic |
| Patient E starting narrowing | 8.4 % at 10 s | Table 8.6 |
| Patient E stent effectiveness | 0.90 to 0.25 over 120 s, sigmoid | Chapter 8, Section 8.3 |
| Patient E residual narrowing at end | 60.0 % | Table 8.6 (120 s) |
| Patient E ratio at 10 s and 120 s | 1.063 and 6.706 | Table 8.6 |
| Status change to deviating | 24.65 s (reference run); 24.60 s in the 16 October capture | Table 8.6; banner of the 16 October capture |
| Status change to significantly deviating | 77.40 s | Table 8.6; banner of the 16 October capture reads 01:17 (77.40 s) |
| Trend warning at 20.6 s | 6 s to the 1.08 threshold, so predicted crossing near 26.6 s | Table 8.6 |
| Trend warning at 63.8 s | 28 s to the 3.25 threshold, so predicted crossing near 91.8 s | Table 8.6 |
| Live stream check | 90.88 s of simulated time reached | Live dashboard, 2026-10-14 |

## Timing and environment

| Number | Value | Source |
|---|---|---|
| Single-command start, first run from a fresh copy | 5 min 35 s (including installs and training) | Clean-copy run, 2026-10-14 (timed in session; not stored in a file) |
| Single-command start, second run | about 6 s | Same copy, second run (timed in session) |
| Session closed | session stops and records an end time when the client disconnects | WebSocket disconnect test, 2026-10-14. The browser tab could not be used for this test, because it froze. |

## Limitations and future work (Chapter 9)

Every limitation named in Section 9.1 is taken from the limitations document (synthetic data, zero-dimensional model with no spatial flow field, single split with the test split evaluated once, in-sample calibration, in-memory session store, prescribed progression schedule, no authentication, no rate limit, single process, per-browser alerts). Every future-work item in Section 9.2 is named in the architecture draft (Windkessel and Young–Tsai terms, Task B pressure-ratio regression), the limitations document (cross-validation and calibration set, real-data validation) or the project context (persistent store and authentication).

## Citations used in these chapters

| Reference | Used for | Status |
|---|---|---|
| [2] Young and Tsai, 1973 | Young–Tsai stenosis loss (Section 9.2) | Verified earlier (report references) |
| [7], [8] | Hagen–Poiseuille relation and parameter order of magnitude (Section 9.1.1) | Verified earlier (report references) |
| [11] Westerhof et al., 2009 | Windkessel (Section 9.2) | Verified earlier (report references) |
| [13] Morris et al., 2016; [14] Taylor et al., 2013 | CFD contrast (Section 9.1.1) | Verified earlier (report references) |
| [21] Dodge et al., 1992 | Vessel dimensions (Section 9.1.1) | Verified earlier, Crossref |
| [24] Ku, 1997 | Viscosity context (Section 9.1.1) | Verified earlier, Crossref |

## Open items

- Nanchen (reference [22]) is verified on Crossref for authors, volume, issue, pages and DOI. Its article text could not be read (the journal returned HTTP 403). The heart-rate range is therefore not sourced to a peer-reviewed text, and Table 5.1 gives 75 bpm as a model default only.
- Test-count totals in the earlier checklists (checklist_ch01-03.md, checklist_ch06-08.md) and in the status notes still show 1,694 and 395. They record the counts measured on 2026-10-13, and they are kept as the record of that run. The current totals are 1,707 and 399.
- The outline's abstract plan still cites 1,694 and 395; the abstract written for the report uses the current totals.
