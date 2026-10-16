# StentGuard Project Report — Figures and Tables

Every figure and table in the report, with its caption, its source, and the chapter that uses it. Numbering is by chapter (Fig. 4.2 = second figure of Chapter 4). Image files are in `docs/report/figures/`.

## How the figures were produced

- **Dashboard screenshots (`fig_01` to `fig_07`, and their `b` companions)**: captured on 16 October 2026 from the current interface, in the light theme at a 1920 × 1080 viewport, with the backend running on the demonstration database after `seed_demo_patients.py --clean-history`. Each monitoring moment was started from a fresh page, so the clock starts at zero. The main shot (`a`) shows the header, the banners and the deviation chart. The companion (`b`) shows the comparison panel at the same moment. Clock readings on screen: Patient A at about 00:05, Patient D at 00:05, Patient E at 00:10–00:11, 00:30–00:31, 01:20–01:21 and 02:00–02:02.
- **Other screenshots**: `fig_dark_patient_e_0120` (dark theme, Patient E at 01:20); `fig_error_patient_list_retry` (the patient list when the overview cannot be loaded, with the retry control); `fig_blood_flow_patient_d` (Patient D's vessels with the flow animation on, scrolled to the vessel view); `fig_ward_30s_seven_patients`, `fig_ward_critical_unacknowledged` (ward at start plus 1.5 s) and `fig_ward_acknowledged` (after acknowledging Patient D's critical alarm). The ward screenshots were captured with `scripts/ui/ward-capture.ts` and the others with a headless Chromium driver of the same kind.
- **Accessibility and layout checks** for the screens above were run with `scripts/ui/capture.ts` (`--axe true`) and `scripts/ui/ward-capture.ts`: no serious or critical violation, and no layout failure (Section 7.3).
- **Diagrams**: `architecture_detailed.png` and `data_flow_monitoring.png` are drawn from the code (sources in `figures/src/*.svg`). The five `stentguard-*.svg` files are copies of `docs/presentation_visuals/`, and `ml_*.svg` are copies of `experiments/exp_0.1.0_random_forest_v1/plots/`. Every SVG also has a PNG rendering of the same name.
- **Removed**: the add-patient screenshot (`fig_08_add_patient_form.png`), because the interface has no add-patient form (patients are created through the API and the seed script).
- **Known capture artifact**: the flattened beat that appeared in the 13 October capture of Figure 8.6b does not appear in the 16 October recapture, so the note on it has been removed.

## Figures

| No. | Caption | File(s) | Source | Chapter |
|---|---|---|---|---|
| Fig. 1.1 | Coronary flow concept illustration (conceptual, not to scale) | `stentguard-coronary-flow-illustration.svg` / `.png` | `docs/presentation_visuals/` | 1.1 |
| Fig. 1.2 | Healthy, stenosed and stented vessel states in the simplified model | `stentguard-vessel-scenarios.svg` / `.png` | `docs/presentation_visuals/` | 1.1, 5.1 |
| Fig. 4.1 | High-level system architecture | `stentguard-architecture.svg` / `.png` | `docs/presentation_visuals/` | 4.1 |
| Fig. 4.2 | As-built architecture at module level | `architecture_detailed.png` | `figures/src/architecture_detailed.svg` | 4.1, 4.2 |
| Fig. 4.3 | Data flow of one monitoring session | `data_flow_monitoring.png` | `figures/src/data_flow_monitoring.svg` | 4.3 |
| Fig. 4.4 | Patient E at 01:20 in the dark theme: second banner, significantly deviating (the same moment as Fig. 8.8) | `fig_dark_patient_e_0120.png` | screenshot, 16 October 2026 | 4.6 |
| Fig. 4.5 | Patient list when the patient overview cannot be loaded: the error state, with a retry control | `fig_error_patient_list_retry.png` | screenshot, 16 October 2026 | 4.6 |
| Fig. 5.1 | Methodology: offline data and model build, live scenario to dashboard | `stentguard-methodology.svg` / `.png` | `docs/presentation_visuals/` | 5.2 |
| Fig. 5.2 | Simulated vessel narrowing close-up (schematic) | `stentguard-vessel-flow-closeup.svg` / `.png` | `docs/presentation_visuals/` | 5.4 |
| Fig. 5.3 | Blood-flow view of Patient D: stented vessel (above) and healthy reference (below), schematic; flow slowed ten times; speed = flow ÷ local area | `fig_blood_flow_patient_d.png` | screenshot, 16 October 2026 | 5.7 |
| Fig. 8.1 | Random Forest feature importance (native, 17 features, validation split) | `ml_feature_importance.svg` / `.png` | `experiments/exp_0.1.0_random_forest_v1/plots/feature_importance.svg` | 8.1 |
| Fig. 8.2 | Calibration curves, one-vs-rest (in-sample for the served model) | `ml_calibration.svg` / `.png` | `experiments/exp_0.1.0_random_forest_v1/plots/calibration.svg` | 8.1 |
| Fig. 8.3 | Patient list with status badges and the PROGRESSIVE tag | `fig_01_patient_list.png` | screenshot, 16 October 2026 | 8.2 |
| Fig. 8.4 | Patient A monitoring about 5 s into the run (a: header, status and chart; b: comparison panel) | `fig_02_patient_a_monitoring.png`, `fig_02b_patient_a_monitoring_comparison.png` | screenshot | 8.2 |
| Fig. 8.5 | Patient D monitoring at 00:05 (a, b) | `fig_03_patient_d_monitoring.png`, `fig_03b_patient_d_monitoring_comparison.png` | screenshot | 8.2 |
| Fig. 8.6 | Patient E at 00:10: within healthy range, trend stable (a, b) | `fig_04_patient_e_0010.png`, `fig_04b_patient_e_0010_comparison.png` | screenshot | 8.3 |
| Fig. 8.7 | Patient E at 00:30: first banner, within healthy range to deviating (a, b) | `fig_05_patient_e_0030_first_banner.png`, `fig_05b_patient_e_0030_first_banner_comparison.png` | screenshot | 8.3 |
| Fig. 8.8 | Patient E at 01:20: second banner, deviating to significantly deviating at 77.40 s (a, b) | `fig_06_patient_e_0120_second_banner.png`, `fig_06b_patient_e_0120_second_banner_comparison.png` | screenshot | 8.3 |
| Fig. 8.9 | Patient E at 02:00: final value reached, holding at 60 % narrowing (a, b) | `fig_07_patient_e_0200_holding.png`, `fig_07b_patient_e_0200_holding_comparison.png` | screenshot | 8.3 |
| Fig. 8.10 | The ward about 30 s after it started: seven patients, five active alarms, critical alarm for Patient D unacknowledged | `fig_ward_30s_seven_patients.png` | screenshot, `ward-capture.ts` | 8.4 |
| Fig. 8.11 | The ward at ward start plus 1.5 s: critical alarm for Patient D unacknowledged | `fig_ward_critical_unacknowledged.png` | screenshot, `ward-capture.ts` | 8.4 |
| Fig. 8.12 | The ward after acknowledging Patient D's critical alarm | `fig_ward_acknowledged.png` | screenshot, `ward-capture.ts` | 8.4 |

## Tables

| No. | Caption | Source | Chapter |
|---|---|---|---|
| Table 2.1 | Comparison of approaches to assessing a coronary stenosis | `docs/report/chapters/ch02_literature_survey.md` §2.5 | 2.5 |
| Table 3.1 | Software stack and versions | `pyproject.toml`; `frontend/package.json`; `requirements-lock.txt` | 3.2 |
| Table 3.2 | Functional requirements FR1 to FR15, traced to routes and components | `backend/app/main.py`; `backend/app/api/*.py`; `frontend/src/components/` | 3.3 |
| Table 3.3 | Non-functional requirements NFR1 to NFR13 and how each is enforced or measured | `docs/simulation_methodology.md` §5; `frontend/src/alarms/`; `scripts/ui/` | 3.4 |
| Table 4.1 | Main modules of each package | `docs/architecture.md`; package directories | 4.2 |
| Table 4.2 | Database tables, key columns and purpose | `backend/app/core/db.py` | 4.4 |
| Table 4.3 | API routes grouped by resource, including the ward (39 routes: 37 HTTP, 2 WebSocket) | `backend/app/api/*.py`; OpenAPI schema; `@router.websocket` decorators | 4.5, App. A |
| Table 4.4 | StreamFrame fields, grouped by block | `backend/app/schemas/simulation.py` | 4.5 |
| Table 5.1 | Model parameters, defaults and provenance tags | `docs/mathematical_model.md` §6 | 5.1 |
| Table 5.2 | Synthetic severity classes | `docs/dataset_methodology.md` §3 | 5.2 |
| Table 5.3 | Dataset sampling ranges and fixed parameters | `docs/dataset_methodology.md` §4 | 5.2 |
| Table 5.4 | The 17 model features in five groups | `docs/ml_methodology.md` §3 | 5.3 |
| Table 5.5 | Status thresholds on the pressure-drop ratio | `backend/app/services/comparison.py` | 5.4 |
| Table 5.6 | Progression, trend and streaming constants | `backend/app/services/progression.py`; `simulation_stream.py` | 5.6 |
| Table 5.7 | Alarm transitions of the ward engine | `backend/app/services/ward.py` (module docstring; `AlarmEngine.update`) | 5.8 |
| Table 6.1 | Technologies, versions and reasons for choosing them | Table 3.1 sources | 6.1 |
| Listings 6.1–6.14 | Excerpts of the source code, copied from the files named in Appendix D (6.12 batcher, 6.13 session runner publish loop, 6.14 alarm transitions) | source files | 6.2, 6.3 |
| Table 7.1 | Automated test counts by area, final run on 16 October 2026 (Python 1,738; frontend 466 in 34 files) | pytest per folder; Vitest run | 7.2 |
| Table 7.2 | Verification runs, 16 and 13 October 2026 | Sections 7.3, 8.3, 8.4 | 7.3 |
| Table 7.3 | Sample test cases, with expected and actual results | test files named in the table | 7.4 |
| Table 8.1 | Candidate comparison on the validation split | `metrics.json` `candidates_val_metrics` | 8.1 |
| Table 8.2 | Test metrics of the refitted Random Forest | `metrics.json` `final_test_metrics` | 8.1 |
| Table 8.3 | Confusion matrix on the test split | `metrics.json` `final_test_metrics.confusion_matrix` | 8.1 |
| Table 8.4 | Per-class results computed from Table 8.3 | arithmetic on Table 8.3 | 8.1 |
| Table 8.5 | Four-patient comparison (Patients A–D) and Patient E's start | 13 October streamed runs; 16 October companion figures for A and D | 8.2 |
| Table 8.6 | Patient E timeline, 150 s run of 13 October | `docs/report/measurements/demo_stream_run.py` | 8.3 |
| Table 8.7 | Ward alarm timeline: reference times (brief) and the 120 s run of 16 October | ward alarm events; `docs/report/measurements/ward_measure_120s.py` | 8.4.1 |
| Table 8.8 | Ward load over 120 s, four runs (two before and two after batching) | `docs/report/measurements/ward_measure_120s_*.json` | 8.4.3 |
| Table 9.1 | Limitations summary by area | `docs/limitations.md` | 9.1 |
| Table A.1 | Routes served by the backend, including the ward | `backend/app/api/*.py` | App. A |
| Table D.1 | Report sections and the repository files that implement them | repository | App. D |
| Table D.2 | Measurement and check records used in the report | `docs/report/measurements/` | App. D |

Table 7.2 and Table 7.3 were renumbered on 16 October 2026: the verification runs are Table 7.2 and the sample tests Table 7.3.

### Reference values for the ward timeline (Table 8.7)

The reference column of Table 8.7 is the timeline given with the project brief: D critical at start; B and C warnings at start; G warning 8.5 s; E warning 24.7 s; F warning 46.2 s; G critical 57.4 s; E critical 77.6 s. Its source is not in the repository. The 120 s run of 16 October 2026 agrees within 0.5 s, and the report gives both. [TODO: attach the run that produced the reference times, if one exists.]

### Measured values for Table 8.8

| Run | Code | CPU (% of one core) | Windows per patient | Mean gap (s) | Longest gap (s) | Result file |
|---|---|---|---|---|---|---|
| 1 | Before batching (`8a9a8fc`) | 121.1 | 97–103 | 1.12–1.20 | 2.11 | `ward_measure_120s_baseline.json` |
| 2 | Before batching (`8a9a8fc`) | 107.3 | 145 | 0.80–0.81 | 1.52 | `ward_measure_120s_baseline_run2.json` |
| 3 | After batching (`c403ba7`) | 66.0 | 146 | 0.80 | 1.18 | `ward_measure_120s_batched.json` |
| 4 | After batching (`c403ba7`) | 43.3 | 146 | 0.80 | 1.20 | `ward_measure_120s_batched_run2.json` |
