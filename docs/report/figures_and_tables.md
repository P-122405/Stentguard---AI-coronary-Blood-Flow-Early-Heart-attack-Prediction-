# StentGuard Project Report — Figures and Tables

Every figure and table planned for the report, with its caption, its source,
and the chapter that uses it. Numbering is by chapter (Fig. 4.2 = second
figure of Chapter 4). Image files are in `docs/report/figures/`.

Fig. 8.6b shows a one-beat capture artifact in its lower chart (noted in Section 8.3).

## How the figures were produced

- **Screenshots (`fig_01`–`fig_08`)**: the real app (FastAPI backend +
  Vite dev server) driven by headless Chrome at a 1920×1080 viewport, light
  theme, on 2026-10-13. The backend ran on a **copy** of
  `data/core/stentguard_core.sqlite3`, so the demo database got no extra
  sessions. Each monitoring moment has a main shot (banners, patient header,
  both vessels) and a `b` companion taken at the same moment (comparison
  panel), because the two do not fit in one 1080-pixel frame. Clock readings
  shown on screen: Patient E at 00:10–00:11, 00:30–00:31, 01:20–01:21 and
  02:02.
- **Diagrams**: `architecture_detailed.png` and `data_flow_monitoring.png`
  are new, drawn from the code (sources in `figures/src/*.svg`). They were rendered from the sources on 2026-10-13 with headless Edge, after the labels and footers were changed to remove repository paths. The five
  `stentguard-*.svg` files are copies of `docs/presentation_visuals/`, and
  `ml_*.svg` are copies of
  `experiments/exp_0.1.0_random_forest_v1/plots/`. Every SVG also has a PNG
  rendering of the same name, for word processors that handle SVG poorly.
- **Known capture artifact**: in `fig_04b` the pressure-drop chart shows
  one flattened beat near t ≈ 8 s. The backend stream has no gap there (the
  2026-10-13 150 s run recorded every frame), so it is a browser-side
  capture artifact, not data. Recapture `fig_04`/`fig_04b` if that chart is
  shown in the report.

## Figures

| No. | Caption | File(s) | Source | Chapter |
|---|---|---|---|---|
| Fig. 1.1 | Coronary flow concept illustration (conceptual, not to scale) | `stentguard-coronary-flow-illustration.svg` / `.png` | `docs/presentation_visuals/` | 1.1 |
| Fig. 1.2 | Healthy, stenosed and stented vessel states in the simplified model | `stentguard-vessel-scenarios.svg` / `.png` | `docs/presentation_visuals/` | 1.1, 5.1 |
| Fig. 4.1 | High-level system architecture | `stentguard-architecture.svg` / `.png` | `docs/presentation_visuals/` | 4.1 |
| Fig. 4.2 | As-built architecture at module level | `architecture_detailed.png` | `figures/src/architecture_detailed.svg` (from `docs/architecture.md` §1–§9; labels and footer carry no repository paths) | 4.1, 4.2 |
| Fig. 4.3 | Data flow of one monitoring session | `data_flow_monitoring.png` | `figures/src/data_flow_monitoring.svg` (from `docs/architecture.md` §11 and `docs/simulation_methodology.md` §4–§6) | 4.3 |
| Fig. 4.4 | Add-patient panel, opened, showing the patient selector and the new-patient label field (caption changed to match the screenshot; the full form was not recaptured) | `fig_08_add_patient_form.png` | screenshot | 4.6 |
| Fig. 5.1 | Methodology: offline data and model build, live scenario to dashboard | `stentguard-methodology.svg` / `.png` | `docs/presentation_visuals/` | 5.2 |
| Fig. 5.2 | Simulated vessel narrowing close-up (schematic) | `stentguard-vessel-flow-closeup.svg` / `.png` | `docs/presentation_visuals/` | 5.4 |
| Fig. 8.1 | Random Forest feature importance (native, 17 features, validation split) | `ml_feature_importance.svg` / `.png` | `experiments/exp_0.1.0_random_forest_v1/plots/feature_importance.svg` | 8.1 |
| Fig. 8.2 | Calibration curves, one-vs-rest (in-sample for the served model; see caption note) | `ml_calibration.svg` / `.png` | `experiments/exp_0.1.0_random_forest_v1/plots/calibration.svg`; caveat from `docs/ml_methodology.md` §7 | 8.1 |
| Fig. 8.3 | Patient list with status badges and the PROGRESSIVE tag | `fig_01_patient_list.png` | screenshot | 8.2 |
| Fig. 8.4 | Patient A monitoring: tracks the healthy reference (a: vessels, b: comparison) | `fig_02_patient_a_monitoring.png`, `fig_02b_patient_a_monitoring_comparison.png` | screenshot | 8.2 |
| Fig. 8.5 | Patient D monitoring: failing stent, significantly deviating (a, b) | `fig_03_patient_d_monitoring.png`, `fig_03b_patient_d_monitoring_comparison.png` | screenshot | 8.2 |
| Fig. 8.6 | Patient E at 00:10: within healthy range, trend stable (a, b) | `fig_04_patient_e_0010.png`, `fig_04b_patient_e_0010_comparison.png` | screenshot | 8.3 |
| Fig. 8.7 | Patient E at 00:30: first banner, within healthy range → deviating at 24.6 s (a, b) | `fig_05_patient_e_0030_first_banner.png`, `fig_05b_patient_e_0030_first_banner_comparison.png` | screenshot | 8.3 |
| Fig. 8.8 | Patient E at 01:20: second banner, deviating → significantly deviating at 77.4 s (a, b) | `fig_06_patient_e_0120_second_banner.png`, `fig_06b_patient_e_0120_second_banner_comparison.png` | screenshot | 8.3 |
| Fig. 8.9 | Patient E at 02:00: final value reached, holding at 60% narrowing (a, b) | `fig_07_patient_e_0200_holding.png`, `fig_07b_patient_e_0200_holding_comparison.png` | screenshot | 8.3 |

## Tables

Table 7.2 (sample tests) is placed in Section 7.4 and Table 7.3 (verification runs) in Section 7.3, following the plan's numbering; the text therefore meets Table 7.3 before Table 7.2.

| No. | Caption | Source | Chapter |
|---|---|---|---|
| Table 2.1 | Comparison of approaches to assessing a coronary stenosis | `docs/report/chapters/ch02_literature_survey.md` §2.5; references [3], [4], [14], [15]; `docs/limitations.md` | 2.5 |
| Table 3.1 | Software stack and versions | `pyproject.toml`; `frontend/package.json`; installed frontend packages; `requirements-lock.txt`; `README.md` "Getting started"; `docs/report/measurements/load_2026-10-13.md` (versions used) | 3.2 |
| Table 3.2 | Functional requirements traced to routes and components | `backend/app/main.py`; `backend/app/api/*.py`; `docs/api.md`; `frontend/src/components/` | 3.3 |
| Table 3.3 | Non-functional requirements and how each is enforced or measured | `docs/simulation_methodology.md` §5; `progression.py` `MAX_STEP_PP`; `docs/dataset_methodology.md` §8, §11; `AlertBanner.tsx`; `docs/report/measurements/load_2026-10-13.md` | 3.4 |
| Table 4.1 | Main modules of each package | `docs/architecture.md` §3; package directories | 4.2 |
| Table 4.2 | Database tables, key columns and purpose | `backend/app/core/db.py` (authoritative, incl. stent progression columns) | 4.4 |
| Table 4.3 | API routes grouped by resource (method, path, purpose); renumbered from 4.1 so that table numbers follow the order of the text | application's OpenAPI schema and WebSocket route, `backend/app/api/*.py`; `docs/api.md` | 4.5, App. A |
| Table 4.4 | StreamFrame fields, grouped by block | `backend/app/schemas/simulation.py`; `docs/api.md` (WebSocket section) | 4.5 |
| Table 5.1 | Model parameters, defaults and provenance tags | `docs/mathematical_model.md` §6 | 5.1 |
| Table 5.2 | Synthetic severity classes (0–9, 10–49, 50–69, 70–99 %) | `docs/dataset_methodology.md` §3; `docs/mathematical_model.md` §7 | 5.2 |
| Table 5.3 | Dataset sampling ranges and fixed parameters | `docs/dataset_methodology.md` §4 | 5.2 |
| Table 5.4 | The 17 model features in five groups | `docs/ml_methodology.md` §3 | 5.3 |
| Table 5.5 | Status thresholds on the pressure-drop ratio (1.08, 3.25), status bands and the classifier classes that map to them | `backend/app/services/comparison.py`; `docs/report/measurements/check_ch5_equations.py` | 5.4 |
| Table 5.6 | Progression, trend and streaming constants (k, step limit, trend window and rates, warning horizon, frame rate, loop) | `backend/app/services/progression.py`; `backend/app/services/simulation_stream.py`; `datasets/stentguard_datasets/windowing.py` | 5.6 |
| Table 7.1 | Automated test counts by area | collected 2026-10-13 (below) | 7.2 |
| Table 7.2 | Sample test cases | test files listed in `outline.md` §7.4 | 7.4 |
| Table 7.3 | Verification runs | `outline.md` §7.3 | 7.3 |
| Table 6.1 | Technologies, versions and reasons for choosing them | Table 3.1 sources; design reasons from Chapter 4 | 6.1 |
| Listings 6.1–6.11 | Excerpts of the source code, copied by line range from the files named in Appendix D (Listing 6.1 is the seeding definitions in 6.2) | source files; the build script of the chapter | 6.2, 6.3 |
| Table 8.1 | Model comparison on the validation split | `docs/ml_methodology.md` §6; `metrics.json` `candidates_val_metrics` | 8.1 |
| Table 8.2 | Final test metrics of the refit Random Forest | `docs/ml_methodology.md` §6; `metrics.json` `final_test_metrics` | 8.1 |
| Table 8.3 | Confusion matrix on the test split | `metrics.json` `final_test_metrics.confusion_matrix` | 8.1 |
| Table 8.4 | Per-class precision, recall and F1 (derived from Table 8.3) | arithmetic on the committed confusion matrix | 8.1 |
| Table 8.5 | Four-patient comparison (Patients A–D) and Patient E's start | `tests/backend/test_seed_demo_patients_and_overview.py`; `docs/report/measurements/demo_stream_run.py` (classifier values); `docs/report/measurements/check_ch5_equations.py` | 8.2 |
| Table 8.6 | Patient E timeline | `docs/report/measurements/demo_stream_run.py` (150 s run, 2026-10-13) | 8.3 |
| Table 9.1 | Limitations summary by area | `docs/limitations.md` section headings | 9.1 |
| Table A.1 | Full API reference with request bodies | `docs/api.md` | App. A |

### Values for the required tables

These are copied from the cited sources so the chapter text can use them
directly.

**Table 8.1 — Model comparison (validation split, n = 433; macro-F1 is the
selection metric)**

| Candidate | Accuracy | Macro precision | Macro recall | Macro F1 |
|---|---|---|---|---|
| Logistic Regression | 0.554 | 0.610 | 0.559 | 0.573 |
| **Random Forest (selected)** | **0.859** | **0.882** | **0.861** | **0.860** |
| Gradient Boosting | 0.852 | 0.868 | 0.855 | 0.854 |

**Table 8.2 — Test metrics (refit Random Forest, evaluated once)**

| Metric | Value |
|---|---|
| Accuracy | 0.9225 |
| Macro precision | 0.9280 |
| Macro recall | 0.9237 |
| Macro F1 | 0.9242 |
| Test windows | 387 |

**Table 8.3 — Confusion matrix (rows = true, columns = predicted)**

| True \ Pred | healthy | mild | moderate | severe |
|---|---|---|---|---|
| healthy | 75 | 21 | 0 | 0 |
| mild | 9 | 95 | 0 | 0 |
| moderate | 0 | 0 | 93 | 0 |
| severe | 0 | 0 | 0 | 94 |

**Table 8.4 — Per-class results (derived from Table 8.3)**

| Class | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| healthy | 75/84 = 0.893 | 75/96 = 0.781 | 0.833 | 96 |
| mild | 95/116 = 0.819 | 95/104 = 0.913 | 0.864 | 104 |
| moderate | 1.000 | 1.000 | 1.000 | 93 |
| severe | 1.000 | 1.000 | 1.000 | 94 |
| Macro average | 0.928 | 0.924 | 0.924 | 387 |

The macro averages reproduce the stored values (0.9280, 0.9237, 0.9242),
which confirms the derivation.

**Table 8.5 — Four-patient comparison (same 2.0 mm × 40 mm vessel, same 80 %
/ 6 mm lesion; only stent effectiveness differs)**

| Patient | Stent effectiveness | Narrowing after stent | Pressure-drop ratio | Status | Notes |
|---|---|---|---|---|---|
| A — well-deployed | 0.95 | 4 % | 1.03 | within healthy range | ML healthy (0.89); lumen area 92.2 % of healthy |
| B — typical | 0.85 | 12 % | 1.10 | deviating | ML healthy (≈ 0.68) though its label is mild |
| C — under-expanded | 0.60 | 32 % | 1.55 | deviating | |
| D — failing | 0.30 | 56 % | 4.85 | significantly deviating | ML moderate (1.00); lumen area 19.4 %; velocity at narrowing 5.17× |
| (E — progressive, start) | 0.90 | 8 % | 1.06 | within healthy range | declines to 0.25 over 120 s |

**Table 8.6 — Patient E timeline**: twelve rows from the 150 s run of 2026-10-13, read from the half-second record and the stored events.

**Table 4.3 — API routes**: 33 rows (32 HTTP operations and one WebSocket route), listed from the OpenAPI schema on 2026-10-13, grouped by resource as in Chapter 4.

**Table 4.2 — Database tables**: `patients`, `procedures`, `vessels`,
`lesions`, `stents`, `monitoring_sessions`, `measurements`, `predictions`,
`events`, with the key columns from `backend/app/core/db.py`.

**Table 4.1 — Main modules**: one table covering the five packages, with the main modules and the responsibility of each.

**Table 4.4 — StreamFrame**: fields and blocks as in `backend/app/schemas/simulation.py`; the patient's readings are the top-level fields, the healthy reference is the `reference` block, and the progression and trend are nested in `comparison`.

**Table 7.1 — Test counts (2026-10-13)**

| Area | Tests |
|---|---|
| `tests/simulation` | 171 |
| `tests/datasets` | 386 |
| `tests/ml` | 304 |
| `tests/backend` | 781 |
| `tests/integration` | 50 |
| `tests/test_scaffold.py` | 2 |
| **pytest total** | **1,694** |
| Frontend (Vitest, 26 files) | 395 |
| TypeScript typecheck / production build | clean / clean |
