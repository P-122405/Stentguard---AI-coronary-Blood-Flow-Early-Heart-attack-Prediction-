# Source checklist — Chapters 6 to 8

Every number, equation reference, figure, table and listing in `ch06_implementation.md`,
`ch07_testing.md` and `ch08_results.md`, with its source. Section references such as
"Section 5.3" are cross-references, not data, and are not listed. Code locations are in the
report's source map (Appendix D).

**Word counts** (method as for Chapters 1 to 5): Chapter 6 — 2,731; Chapter 7 — 1,400;
Chapter 8 — 2,814.

Targets were about 2,500, 2,000 and 3,000 words. Chapter 7 is below its target. Its
sections cover the strategy, the counts, the verification runs and the sample tests in
full, but the prose is shorter than planned.

## Listings (Chapter 6)

Each listing is copied from the source file by line range, by the script that builds the
chapter. Omitted lines are marked with an ellipsis. The line ranges are fixed in the
build script, and each range was printed and checked before inclusion.

| Listing | Content | Source |
|---|---|---|
| 6.1 | Demonstration patient definitions | `scripts/seed_demo_patients.py` lines 79–92 |
| 6.2 | Baseline and lesion resistance | `simulation/stentguard_sim/physics/resistance.py` lines 27–33, 49–57 |
| 6.3 | Stent substitution | `simulation/stentguard_sim/physics/stent.py` lines 13, 19–20, 25–29 |
| 6.4 | Healthy reference configuration | `backend/app/services/healthy_reference.py` lines 21, 25, 30–38 |
| 6.5 | Status bands | `backend/app/services/comparison.py` lines 51–55, 62–63, 75–80 |
| 6.6 | Within-class shuffle and largest-remainder allocation | `datasets/stentguard_datasets/splitting.py` lines 96–100, 215, 221–228 |
| 6.7 | Sliding-window loop | `datasets/stentguard_datasets/windowing.py` lines 137, 141–150, 164–167 |
| 6.8 | Winner by macro-F1; refit on training plus validation | `ml/stentguard_ml/training/model_selection.py` lines 137, 142, 154–159, 165–167 |
| 6.9 | Progression plan | `backend/app/services/progression.py` lines 146, 154–156, 174–180, 197–198 |
| 6.10 | Trend direction with hysteresis; time to threshold | `backend/app/services/progression.py` lines 245, 271–279, 282–284 |
| 6.11 | Status-change detection in the session trace | `frontend/src/hooks/useSessionTrace.ts` lines 70–75, 82–89 |

## Numbers (Chapter 6)

| Value | Meaning | Source |
|---|---|---|
| 3.11.9; 2.4.6; 0.141.1; 0.52.4; 2.13.5; 2.15.0; 1.9.1; 25.0.1; 1.6.0; 6.0.3 | Python and Python package versions | `requirements-lock.txt`; Table 3.1 |
| 18.3.1; 5.9.3; 5.4.21; 2.1.9; 16.3.2; 25.0.1 | frontend versions | installed packages, read 2026-10-13 (Table 3.1) |
| 9.1.1; 1.4.0; 0.28.1; 6.168.0 | test package versions | `requirements-lock.txt` |
| 3.11 | minimum Python version | `pyproject.toml` |
| nine tables | database | `backend/app/core/db.py` |
| seven patients | demonstration patients | `scripts/seed_demo_patients.py` (`DEMO_PATIENTS`) |
| 80 %, 6 mm, 2.0 mm, 40 mm | seeded lesion and vessel | `scripts/seed_demo_patients.py` (`LESION_SEVERITY_PCT`, `LESION_LENGTH_MM`, `VESSEL_RADIUS_MM`, `VESSEL_LENGTH_MM`) |
| 0.90 to 0.25 over 120 s, sigmoid | Patient E progression | `scripts/seed_demo_patients.py` |
| 1 percentage point | largest step | `backend/app/services/progression.py` (`MAX_STEP_PP`) |
| 0.001 and 0.0005 per s | hysteresis thresholds | `backend/app/services/progression.py` |
| 30 s | trend warning horizon | `backend/app/services/simulation_stream.py` (`TREND_WARNING_S`) |
| two cycles; one cycle | window and step | `datasets/stentguard_datasets/windowing.py` |
| 1.08; 3.25 | status thresholds | `backend/app/services/comparison.py` |
| 4 classes; 3 splits | classes and splits | `simulation/stentguard_sim/scenarios/presets.py`; `splitting.py` |

## Numbers (Chapter 7)

| Value | Meaning | Source |
|---|---|---|
| 171; 386; 304; 781; 50; 2; 1,694 | Python test counts by area and total | pytest collection, 2026-10-13 (run in this session) |
| 395 in 26 files | frontend tests | `npm test`, 2026-10-13: 26 files, 395 passed |
| clean | frontend type check | `npm run typecheck`, 2026-10-13: exit 0 |
| 1,694 passed, 2 warnings, 277 s | full backend run | pytest run, 2026-10-13 (after Part A) |
| 10 | sample tests in Table 7.2 | each run individually, 2026-10-13: 9 backend (15 cases with parametrisation) and 1 frontend; all passed |
| 11.25 % | residual of 75 % at effectiveness 0.85 | arithmetic: 75 × 0.15 (test S2) |
| 1.0, 1.08, 1.080001, 3.25, 3.250001, 50.0 | test inputs (B1) | test parameters, `test_status_thresholds` |
| 1.0266, 1.1001, 1.5515, 4.8520, 1.0594 | seeded ratios (B2) | test expected values, `test_overview_reports_the_physics_status_for_each_seeded_patient` |
| 3,730 frames | frames in the 150 s Patient E run | `demo_stream_run.py` output, 2026-10-13 (second run) |
| 20.60 s; 24.65 s; 63.81 s; 77.40 s | Patient E events | `demo_stream_run.py` output (events and their messages), 2026-10-13 |
| about 0.05 s | agreement with the recorded demonstration timeline | comparison of the event times with the times recorded in the demonstration script |
| 249 to 250 frames; 3.25 to 3.32 s | Patients A to D, 10 s runs | `demo_stream_run.py` output, 2026-10-13 |
| 0.041 / 0.276 mmHg; 0.019 / 0.123 m/s; about 15 % | switch and in-beat jumps | `docs/report/measurements/switch_jump.py`, 2026-10-13 |
| 76 checks passed | equation check | `docs/report/measurements/check_ch5_equations_2026-10-13.txt` |
| 280; 280,280; 2,758; 167/37/36; 196/43/41 | dataset counts | regeneration in memory and persisted metadata, 2026-10-13 (Part A) |

## Numbers (Chapter 8)

| Value | Meaning | Source |
|---|---|---|
| 433 | validation windows | `metrics.json` (`split_counts.n_val`) |
| 387 | test windows | `metrics.json` (`final_test_metrics.n_samples`) |
| 0.554, 0.610, 0.559, 0.573 | logistic regression validation metrics | `metrics.json` (`candidates_val_metrics.logistic_regression`) |
| 0.859, 0.882, 0.861, 0.860 | Random Forest validation metrics | `metrics.json` (`candidates_val_metrics.random_forest`) |
| 0.852, 0.868, 0.855, 0.854 | gradient boosting validation metrics | `metrics.json` (`candidates_val_metrics.gradient_boosting`) |
| 0.9225; 0.9280; 0.9237; 0.9242 | test accuracy, macro precision, macro recall, macro F1 | `metrics.json` (`final_test_metrics`) |
| 75, 21, 0, 0; 9, 95, 0, 0; 0, 0, 93, 0; 0, 0, 0, 94 | confusion matrix | `metrics.json` (`final_test_metrics.confusion_matrix`) |
| 30 | misclassified windows, all healthy and mild | arithmetic from the confusion matrix (21 + 9) |
| 0.893 / 0.781 / 0.833; 0.819 / 0.913 / 0.864; 1.000 | per-class precision, recall, F1 | computed from the confusion matrix (Table 8.4); macro averages 0.928, 0.924, 0.924 reproduce the stored values |
| 96; 104; 93; 94 | class supports | row sums of the confusion matrix |
| 0.1756; 0.1439; 0.1211 | top three native importances | `metrics.json` (`feature_importance.features`) and the plot caption (Fig. 8.1) |
| 2.6 × 10⁻⁸ | mean Brier score | `metrics.json` (`calibration.mean_brier_score` = 2.566 × 10⁻⁸); in-sample |
| 4 %; 12 %; 32 %; 56 %; 8 % | residual narrowing, A to E start | arithmetic: 80 × (1 − effectiveness) |
| 1.03; 1.10; 1.55; 4.85; 1.06 | pressure-drop ratios | `check_ch5_equations.py` output; test B2 |
| 0.89; 0.68; 0.98; 1.00; 0.71 | classifier confidence at 5 s, A to E | `demo_stream_run.py` output, 2026-10-13 |
| 92.2 %; 19.4 % | lumen area as share of healthy, A and D | `check_ch5_equations.py` (area ratio) and Fig. 8.4b; Fig. 8.5b |
| 5.17 times | velocity at narrowing for D | `check_ch5_equations.py` (5.165) and Fig. 8.5b |
| 8.4 %; 10.1 %; 15.9 %; 33.8 %; 38.1 %; 50.3 %; 56.2 %; 60.0 % | Patient E residual narrowing at the timeline times | `demo_stream_run.py` output (half-second record), 2026-10-13 |
| 1.063; 1.073; 1.080; 1.094; 1.150; 1.630; 1.874; 3.316; 4.913; 6.706; 6.709 | Patient E ratios at the timeline times | `demo_stream_run.py` output, 2026-10-13 |
| 20.6 s; 6 s | first trend warning and its estimate | `demo_stream_run.py` events, 2026-10-13 |
| 24.65 s; 10 % | status change to deviating | events; half-second record |
| 40.5 s; 0.50; 15.9 % | classifier change to mild | half-second record, 2026-10-13 |
| 63.8 s; 28 s; 3.25 | second trend warning | events, 2026-10-13 |
| 77.4 s; 77.0 s | status change; classifier change to moderate | events; half-second record |
| 13.6 s | interval from second warning to status change | arithmetic: 77.40 − 63.81 |
| about 16 s | interval from first status change to classifier change | arithmetic: 40.53 − 24.65 |
| 0.0223 per s | trend rate on the 02:02 companion screenshot, 16 October 2026 | Fig. 8.9b (screenshot, `fig_07b_patient_e_0200_holding_comparison.png`) |
| 0.68 (68 %) | Patient B classifier confidence; limitation note | `demo_stream_run.py` output; the note in the comparison panel |
| 0.573; 0.860 | validation macro-F1, logistic regression and Random Forest | `metrics.json` |
| 1.08; 3.25; 10 % | thresholds and class boundary | `comparison.py`; `presets.py` |
| 150 s; 120 s; 130 s | run length, progression length | `demo_stream_run.py`; Patient E seeding |

## Equations referenced (Chapters 6 and 8)

| Equation | Where referenced | Verified by |
|---|---|---|
| (5.3), (5.4) resistance | Listing 6.2; Section 8.4 (inverse fourth power) | equation check (Chapter 5) |
| (5.10) stent residual | Listing 6.3 | equation check |
| (5.12) largest-remainder allocation | Listing 6.6 | equation check |
| (5.14) selection key; (5.15) refit | Listing 6.8 | equation check and the model-selection tests |
| (5.22) progression step rule | Listing 6.9 | equation check |
| (5.24) to (5.26) trend and hysteresis | Listing 6.10 | equation check |

## Figures

| Figure | File | Source and check |
|---|---|---|
| Fig. 4.4 | `docs/report/figures/fig_dark_patient_e_0120.png` | Screenshot of the dashboard, 2026-10-13. The image shows the add-patient panel opened, with the patient selector and the new-patient label field. The caption was changed to describe that. A recapture showing the full form was not made (see Section 8.3 of the report). |
| Fig. 8.1 | `docs/report/figures/ml_feature_importance.png` | Copy of the experiment plot; values checked against `metrics.json`. The top three values match the caption. |
| Fig. 8.2 | `docs/report/figures/ml_calibration.png` | Copy of the experiment plot; Brier 0.0000 at four-decimal display; in-sample caveat stated in the caption. |
| Fig. 8.3 | `docs/report/figures/fig_01_patient_list.png` | Opened and checked (16 October 2026): status badges for the seeded patients and the PROGRESSIVE tag on Patient E. |
| Fig. 8.4 | `docs/report/figures/fig_02_patient_a_monitoring.png` | Opened and checked: vessels at one scale; Patient A stented, 4 % narrowing. |
| Fig. 8.4b | `docs/report/figures/fig_02b_patient_a_monitoring_comparison.png` | Opened and checked: comparison panel; within healthy range; ML healthy 0.89; lumen 92.2 %. |
| Fig. 8.5 | `docs/report/figures/fig_03_patient_d_monitoring.png` | Opened and checked: Patient D, 56 % narrowing, at 00:00. |
| Fig. 8.5b | `docs/report/figures/fig_03b_patient_d_monitoring_comparison.png` | Opened and checked: significantly deviating, 4.85 times, lumen 19.4 %, velocity 5.17 times; the classifier reads "warming up" at 00:01, which the text states. |
| Fig. 8.6 | `docs/report/figures/fig_04_patient_e_0010.png` | Opened and checked: 8.5 % narrowing, tightening, at 00:10. |
| Fig. 8.6b | `docs/report/figures/fig_04b_patient_e_0010_comparison.png` | Opened and checked: within healthy range, trend stable, classifier healthy 71 %, at 00:11. **The lower chart contains one flattened beat near 8 s.** The figure register records this as a capture artifact of the screenshot. Not recaptured; the text says so. |
| Fig. 8.7 | `docs/report/figures/fig_05_patient_e_0030_first_banner.png` | Opened and checked (16 October 2026): banner for the change to deviating at 24.60 s in that capture (24.65 s in the reference run). |
| Fig. 8.7b | `docs/report/figures/fig_05b_patient_e_0030_first_banner_comparison.png` | Opened and checked: deviating and healthy, with the disagreement note. |
| Fig. 8.8 | `docs/report/figures/fig_06_patient_e_0120_second_banner.png` | Opened and checked (16 October 2026): banner for the change to significantly deviating at 77.40 s. |
| Fig. 8.8b | `docs/report/figures/fig_06b_patient_e_0120_second_banner_comparison.png` | Opened and checked: significantly deviating and moderate, at 01:21. |
| Fig. 8.9 | `docs/report/figures/fig_07_patient_e_0200_holding.png` | Opened and checked: 60 % narrowing, final value, holding. |
| Fig. 8.9b | `docs/report/figures/fig_07b_patient_e_0200_holding_comparison.png` | Opened and checked: significantly deviating and moderate; trend still rising at 02:02 (stated in the text). |

## Tables

| Table | Content | Source |
|---|---|---|
| 6.1 | Technologies, versions and reasons | Table 3.1 sources; design reasons from Chapter 4 |
| 7.1 | Test counts by area | pytest collection, 2026-10-13; Vitest run |
| 7.2 | Sample test cases | test functions named; each run individually, 2026-10-13 |
| 7.3 | Verification runs | Section 7.3 runs, all on 2026-10-13 |
| 8.1 | Candidate comparison, validation split | `metrics.json` |
| 8.2 | Test metrics | `metrics.json` |
| 8.3 | Confusion matrix | `metrics.json` |
| 8.4 | Per-class results | computed from Table 8.3 |
| 8.5 | Four-patient comparison | `check_ch5_equations.py`; `demo_stream_run.py`; Figs 8.3–8.5 |
| 8.6 | Patient E timeline | `demo_stream_run.py` half-second record and events, 2026-10-13 |

## Items still open

| Item | Status |
|---|---|
| Fig. 4.4 full form | The screenshot shows only the first step of the add-patient panel. A recapture showing the full form was not made. |
| Fig. 8.6b capture artifact | One flattened beat in the lower chart. Not recaptured. |
| Table 7.2 and Table 7.3 numbering | The spec's numbering puts Table 7.3 (verification runs, Section 7.3) before Table 7.2 (sample tests, Section 7.4) in the text. Numbers follow the spec, not the order of appearance. |
| Table 4.1 (routes) numbering | As in Chapter 4: spec numbering retained; see the report summary. |
