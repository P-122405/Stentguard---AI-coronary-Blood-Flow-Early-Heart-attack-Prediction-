# StentGuard Project Report — Outline

Structure follows the usual Indian final-year B.E./B.Tech. project report.
This file is the plan only: for every section it lists the facts, numbers,
files and docs the chapter text will draw on. No chapter text is written
here.

Conventions used below:
- Paths are relative to the repository root.
- `Fig. x.y` / `Table x.y` numbers match `docs/report/figures_and_tables.md`.
- `[n]` numbers match `docs/report/references.md`.
- "Measured" means a value from an actual run recorded in the docs or in this
  project's git history, not an estimate.
- Every figure is synthetic: the report must keep the repo's non-clinical
  framing (`README.md` "Non-clinical scope"; `docs/architecture.md` §17–18).

---

## Front matter

### Title page
- Placeholder: project title, student names and roll numbers, guide, department, college, university, academic year.
- Suggested title from the app itself: "StentGuard: Intelligent Monitoring of Coronary Blood Flow" (`frontend/src/App.tsx` header text; `README.md` line 1–3).

### Certificate
- Placeholder (guide, HoD, college seal).

### Declaration
- Placeholder (student declaration of original work).

### Acknowledgement
- Placeholder.

### Abstract
- One paragraph, about 250 words, drawing on:
  - What it is: a non-clinical research prototype that simulates pulsatile flow through a healthy, stenosed or stented coronary segment with a 0D algebraic model, classifies flow state with a Random Forest, and streams both to a live dashboard next to a simulated healthy reference (`PROJECT_CONTEXT.md` §1; `README.md` "What's implemented").
  - Dataset: 280 simulation runs → 2,758 feature windows, 17 features, 4 synthetic classes (`experiments/exp_0.1.0_medium_seed20260823/manifest.json`; `docs/ml_methodology.md` §3).
  - Result: Random Forest selected on validation macro-F1 0.860; one-time test accuracy 0.9225, macro-F1 0.9242 on 387 windows (`docs/ml_methodology.md` §6).
  - Monitoring: per-frame comparison with the healthy reference, status thresholds 1.08 / 3.25 on the pressure-drop ratio (`backend/app/services/comparison.py` lines 62–63); a simulated progression (Patient E, 0.90 → 0.25 over 120 s) crosses both thresholds live (`docs/demo_script.md` Part 4).
  - Testing: 1,694 backend/ML/simulation tests and 395 frontend tests passing (`README.md` "Testing").
  - Explicit statement that it is not a medical device (`frontend/src/components/DisclaimerBanner.tsx`; `docs/limitations.md` "Clinical / generalization limitations").

### Table of contents, list of figures, list of tables, list of abbreviations
- Lists generated from `docs/report/figures_and_tables.md`.
- Abbreviations to define: 0D, 1D, CFD, FFR, ISR, PCI, DES, ML, RF, LogReg, GB, API, REST, WS, SQL, UI, ΔP, MLD.

---

## Chapter 1 — Introduction

### 1.1 Background
- Coronary artery narrowing reduces the lumen and raises the pressure drop across the segment; stents restore the lumen; in-stent restenosis can re-narrow it [1], [5], [6].
- Fig. 1.1 (coronary-flow concept illustration) and Fig. 1.2 (healthy / stenosed / stented vessel states), both labelled "conceptual, not to scale" in their own SVG text (`docs/presentation_visuals/stentguard-coronary-flow-illustration.svg`, `stentguard-vessel-scenarios.svg`).

### 1.2 Motivation
- Teaching/research need for a transparent, fast, inspectable model of how narrowing changes pressure, flow and velocity, which full CFD does not give in real time [13], [14].
- The architecture draft's stated problem and goals: `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §2 "Problem statement", §3 "Project goals".

### 1.3 Problem statement
- From `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §2, restated against what was actually built (`docs/architecture.md` §1 "System overview").
- Must include the non-goals from the draft §4 and the medical disclaimer from §6.

### 1.4 Objectives
- Derived from the as-built capability list in `README.md` "What's implemented" and "Current capabilities":
  1. A reduced-order, testable physics model of stenosis and stent effect (`simulation/stentguard_sim/`).
  2. A reproducible synthetic dataset with leakage prevention (`datasets/stentguard_datasets/`; `docs/dataset_methodology.md` §8).
  3. A flow-state classifier chosen by a pre-declared protocol (`ml/stentguard_ml/training/model_selection.py`).
  4. A continuous, patient-linked monitor with a simulated healthy reference and status alerts (`backend/app/services/simulation_stream.py`, `healthy_reference.py`, `comparison.py`).
  5. A simulated progression to demonstrate a status change live (`backend/app/services/progression.py`).

### 1.5 Scope
- In scope / out of scope taken from `docs/mathematical_model.md` §4–5 (assumptions, "not CFD", "not a mechanical stent simulation") and `PROJECT_CONTEXT.md` §9 "Deliberate non-goals" (no auth, in-memory session store, single split).

### 1.6 Organisation of the report
- One sentence per chapter 2–10.

---

## Chapter 2 — Literature Survey

The repository contains no literature survey of its own; this chapter is
built from the references in `docs/report/references.md`. Where it states
what StentGuard does, it points to the repo docs below.

### 2.1 Coronary stenosis and in-stent restenosis
- Haemodynamic significance of stenosis and coronary flow reserve [1]; stenosis pressure-loss models [2].
- Fractional flow reserve as the clinical functional index [3], and FFR-guided PCI [4].
- In-stent restenosis in the DES era: mechanisms, incidence, time course of months [5], [6].
- Link to the project: StentGuard's stent effect is a single scalar, `residual = pre × (1 − effectiveness)` (`simulation/stentguard_sim/physics/stent.py::apply_stent`; `docs/mathematical_model.md` §3), and its progression is a prescribed, time-compressed schedule, not a model of ISR biology (`docs/limitations.md` "Simulated progression limitations").

### 2.2 Reduced-order haemodynamic models vs CFD
- Hagen–Poiseuille law and its history [9]; vascular flow textbooks [7], [8].
- 0D/1D lumped models and the Windkessel [10], [11]; mathematical framework [12].
- CFD in cardiovascular medicine and CT-derived FFR [13], [14].
- Link to the project: StentGuard is purely algebraic 0D (no ODE state, no Windkessel), with `R_base` and `R_extra` from one Hagen–Poiseuille family (`docs/mathematical_model.md` §1, §3); the draft's proposed Windkessel and Young–Tsai terms were not implemented (`docs/architecture.md` §16 A; `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §11 Eq. 2, Eq. 6).

### 2.3 Machine learning for flow-state classification
- ML surrogates for FFR from imaging [15].
- Random Forests [16]; scikit-learn [17]; Brier score for probability quality [18].
- Link to the project: three fixed-hyperparameter candidates, selection on validation only (`docs/ml_methodology.md` §5–6).

### 2.4 Existing monitoring tools
- Clinical tools measure FFR invasively with a pressure wire [3] or estimate it from CT with CFD [14] or ML [15]; neither runs as a continuous, inspectable classroom simulator.
- No repo source: the project did not survey commercial tools. Keep this section to what the cited papers support.

### 2.5 Research gap
- An open, fully tested, end-to-end chain (physics → dataset → classifier → live monitor) with every simplification stated, for teaching and research.
- Draws on: `docs/architecture.md` §18 "Claims audit" (what is SUPPORTED / NOT ESTABLISHED) so the gap is not overstated.

---

## Chapter 3 — System Requirements

### 3.1 Hardware requirements
- The repo does not specify hardware. Record the development machine: Windows 11 Home (this project's development environment). Fill in CPU and RAM.
- Measured load figures to quote: one simulation 1.4 to 2.1 ms (measured 2026-10-13) (`PROJECT_CONTEXT.md` §4); Patient E's 152-step progression plan builds in 0.27 to 0.33 s (measured 2026-10-13) (`docs/api.md` "Simulated progression"); stream emits at 25 Hz (`backend/app/services/simulation_stream.py`, `BACKEND_EMIT_HZ = 25.0`).

### 3.2 Software requirements
- Table 3.1 from `PROJECT_CONTEXT.md` §2 and `pyproject.toml`: Python ≥ 3.11 (developed on 3.11.9), FastAPI ≥ 0.110, Uvicorn ≥ 0.27, Pydantic ≥ 2.6, scikit-learn ≥ 1.4, pyarrow ≥ 15, joblib ≥ 1.3, PyYAML ≥ 6, SQLite via stdlib `sqlite3`.
- Frontend (`frontend/package.json`): React 18.3, Vite 5.4, TypeScript 5.5, Vitest 2.1, Testing Library, jsdom; Node.js 24.18.0 / npm 11.16.0 (`README.md` "Getting started").
- Exact pinned environment: `requirements-lock.txt`.
- Cite [19], [20].

### 3.3 Functional requirements
- Table 3.2, one row per capability, each traced to its route or component:
  - list patients with status and narrowing (`GET /monitoring/patient-overview`; `frontend/src/components/PatientList.tsx`)
  - record patient / procedure / vessel / lesion / stent (`POST /patients`, `/procedures`, `/vessels`, `/vessels/{id}/lesions`, `/vessels/{id}/stents`; `ClinicalContextPanel.tsx`)
  - start / stop monitoring (`POST /monitoring/sessions`, `/start`, `/stop`)
  - live stream with healthy reference and comparison (`WS /simulation/{id}/stream`)
  - ML flow-state per window (`InferenceService`; `MLPredictionPanel.tsx`)
  - status-change alerts and trend warnings (`AlertBanner.tsx`; events table)
  - history (`GET /monitoring/sessions/{id}/measurements|predictions|events`)
  - preset scenarios and one-off prediction (`GET /scenarios`, `POST /ml/predict`)
- Source list: `PROJECT_CONTEXT.md` §5; `docs/api.md`.

### 3.4 Non-functional requirements
- Table 3.3:
  - Non-clinical disclaimer everywhere (one `NON_CLINICAL_DISCLAIMER` constant, `backend/app/schemas/inference.py`; `PROJECT_CONTEXT.md` §10).
  - Real-time pacing 1:1 simulated:wall clock at 25 Hz (`docs/simulation_methodology.md` §5).
  - Smoothness: a progression step changes narrowing by ≤ 1 percentage point and switches at the flow minimum (`progression.py` `MAX_STEP_PP`; `docs/demo_script.md` Q15: switch jump ≈ 16% of the in-beat jump).
  - Reproducibility: seeded sampling, deterministic splits, frozen model with manifest hashes (`docs/dataset_methodology.md` §11; `docs/ml_methodology.md` §9).
  - Leakage prevention enforced in code (`check_leakage_columns`; `docs/dataset_methodology.md` §8).
  - Resource hygiene: a disconnected viewer stops its session (`simulation_stream.py` docstring "CONTINUOUS MONITORING").
  - Accessibility of alerts: `role="alert"`, icon + border pattern, not colour alone (`AlertBanner.tsx` docstring).
  - Testability: 1,694 + 395 automated tests (Table 7.1).

---

## Chapter 4 — System Design

### 4.1 System architecture
- Fig. 4.1 high-level architecture (`docs/presentation_visuals/stentguard-architecture.svg`).
- Fig. 4.2 module-level as-built architecture (`docs/report/figures/architecture_detailed.png`, source `figures/src/architecture_detailed.svg`).
- Text from `docs/architecture.md` §1–2, §5, §12 (lifecycle, singletons) and `PROJECT_CONTEXT.md` §3, §10 (directory ownership: no HTTP in `simulation/`, no physics in `backend/`).

### 4.2 Module design
- One subsection per package, from `PROJECT_CONTEXT.md` §3:
  - `simulation/stentguard_sim/` (parameters, units, physics, solver, results, vessel geometry)
  - `datasets/stentguard_datasets/` (schema, windowing, features, sampling, splitting, manifest, validation)
  - `ml/stentguard_ml/` (loader, training, model_selection, evaluation, persistence, experiment_record)
  - `backend/app/` (api, schemas, services, core)
  - `frontend/src/` (api, hooks, components)
- Singleton service pattern `get_x()` / `reset_x()` (`PROJECT_CONTEXT.md` §10).

### 4.3 Data flow
- Fig. 4.3 monitoring-session data flow (`docs/report/figures/data_flow_monitoring.png`).
- Plain vs clinical flow diagrams in `PROJECT_CONTEXT.md` §4 and `docs/architecture.md` §11.
- Key design point: clinical tables store a pointer (`simulation_session_id`), never a second copy of the trajectory (`backend/app/schemas/monitoring.py` docstring).

### 4.4 Database design
- Table 4.2 from `backend/app/core/db.py` (authoritative; `PROJECT_CONTEXT.md` §6 predates the progression columns): `patients`, `procedures`, `vessels`, `lesions`, `stents` (incl. `progression_final_effectiveness`, `progression_duration_s`, `progression_shape`), `monitoring_sessions`, `measurements`, `predictions`, `events`.
- Event types actually written: `comparison_status_changed`, `trend_warning`, `flow_state_severe` (`simulation_stream.py::_record_monitoring_snapshot`).
- Write throttling: measurements ≤ 1 per simulated second (`MEASUREMENT_RECORD_INTERVAL_S = 1.0`), predictions only on change.
- No ORM, hand-written migration guarded by `PRAGMA table_info` (`PROJECT_CONTEXT.md` §6).

### 4.5 API design
- Table 4.1 (routes) from `PROJECT_CONTEXT.md` §5, checked against `backend/app/api/*.py` (10 router modules).
- WebSocket contract: control messages `pause` / `resume` / `stop`; close codes 4404 / 4409 (`docs/api.md` "WS /simulation/{session_id}/stream").
- StreamFrame fields incl. `reference`, `comparison`, `comparison.trend`, `comparison.progression` (`docs/api.md`; `backend/app/schemas/simulation.py`).
- Error convention: domain `ValueError` / `KeyError` subclasses mapped to HTTP codes in routers (`PROJECT_CONTEXT.md` §10).

### 4.6 Frontend design
- Two views: patient list → analysis view (`frontend/src/components/SimulationPanel.tsx`).
- Components and hooks from `PROJECT_CONTEXT.md` §3 (VesselCanvas, MetricsPanel, ComparisonPanel, AlertBanner, MLPredictionPanel, useSimulation, useSimulationStream, useSessionTrace).
- Deliberate choices: no chart library (inline SVG), no state library, one CSS file (`PROJECT_CONTEXT.md` §2).
- Fig. 4.4 Add-patient form: removed on 16 October 2026 (the interface has no add-patient form).

---

## Chapter 5 — Methodology

### 5.1 Physics model
- Equations from `docs/mathematical_model.md` §3: `A = πr²`, `r_eff = r0(1 − s/100)`, `R_base = 8ηL/(πr0⁴)`, `R_extra = 8ηL_sten/π · (1/r_eff⁴ − 1/r0⁴)`, `Q(t) = Q_mean(1 + A sin 2πt/T)`, `ΔP = Q·R`, `P_inlet = P_ref + ΔP_total`, `v = Q/A`.
- Assumptions §4; limitations §5.
- Table 5.1 parameters and provenance tags (§6): r0 2.0 mm, L 40 mm, L_sten 6 mm, HR 75 bpm, Q_mean 2.0 mL/s, amplitude 0.4, P_ref 60 mmHg, η 3.5×10⁻³ Pa·s, dt 0.01 s, duration 10 s.
- Calibration record §10 (2026-08-23).
- Code: `simulation/stentguard_sim/physics/resistance.py`, `solver.py::run_simulation`.
- Fig. 5.2 vessel close-up (`docs/presentation_visuals/stentguard-vessel-flow-closeup.svg`).
- Cite [7]–[9].

### 5.2 Dataset generation
- Fig. 5.1 offline/live methodology (`docs/presentation_visuals/stentguard-methodology.svg`).
- Table 5.2 severity classes 0–9 / 10–49 / 50–69 / 70–99 % and the (9, 10) gap handling (`docs/dataset_methodology.md` §3).
- Table 5.3 sampling ranges: HR 60–100, Q_mean 1.5–2.5, amplitude 0.3–0.5, r0 1.8–2.2; stent effectiveness 0.6–0.95 for pairs (§4).
- Windowing: drop 2 warm-up cycles, 2-cycle windows on a 1-cycle step (§6).
- Medium dataset actuals: 280 runs (200 standalone + 40 pre/post pairs), 240 cases, 280,280 raw rows, 2,758 feature rows; class split 69 / 75 / 66 / 70 runs; case split 167 / 37 / 36 (`experiments/exp_0.1.0_medium_seed20260823/manifest.json`; §14).
- Leakage policy §8; grouped, stratified 70/15/15 split by case (`datasets/stentguard_datasets/splitting.py::assign_splits`).
- CLI: `scripts/generate_dataset.py --size medium --seed 20260823 --write`.

### 5.3 ML pipeline
- Table 5.4 the 17 features in five groups (`docs/ml_methodology.md` §3).
- Candidates and fixed hyperparameters (§5): LogReg with StandardScaler; RF 300 trees, `class_weight="balanced"`; GB sklearn defaults.
- Three-stage protocol: select on val → refit on train+val → test once (§6; `model_selection.py`).
- Importance and calibration on validation only, and why the stored calibration is in-sample (§7).
- Cite [16]–[18].

### 5.4 Healthy reference and comparison
- Reference = same config, 0% stenosis, no stent, same simulator call, same time grid (`backend/app/services/healthy_reference.py::healthy_reference_config`; `docs/demo_script.md` Q11).
- Comparison arithmetic and status thresholds: ratio ≤ 1.08 within healthy range, ≤ 3.25 deviating, above significantly deviating (`backend/app/services/comparison.py`, `status_for_pressure_drop_ratio`).
- Why the dashboard leads with pressure drop, not absolute pressure (`docs/demo_script.md` Q13).
- Contrast with FFR [3]: the ratio is a synthetic comparison to a simulated reference, not FFR.

### 5.5 Continuous streaming
- Replay, not live computation; whole-cycle loop after the first pass; 1:1 pacing at 25 Hz (`docs/simulation_methodology.md` §4–5; `docs/demo_script.md` Q12).
- ML re-scored for each new 2-beat window (`simulation_stream.py::ml_window_position`).
- Stop on disconnect (`simulation_stream.py` docstring).

### 5.6 Progression model
- Prescribed schedule, linear or sigmoid (steepness 10), one simulator run per heartbeat, ≤ 1 pp per step, switch at flow minimum, hold after the final value (`backend/app/services/progression.py` module docstring; `docs/demo_script.md` Q14–Q15).
- Trend: slope of the ratio over the last 10 s, linear time-to-threshold estimate, hysteresis (enter above 0.001/s, return below 0.0005/s); `trend_warning` when the estimate first drops below 30 s (`progression.py::compute_trend`; `simulation_stream.py` `TREND_WARNING_S`; `docs/demo_script.md` Q16).
- Patient E settings 0.90 → 0.25 over 120 s, sigmoid (`scripts/seed_demo_patients.py`).
- Cite [5], [6] for real ISR time scales (weeks to months) vs the compressed demo.

---

## Chapter 6 — Implementation

### 6.1 Technologies used
- Same stack as Table 3.1; why each was chosen (no ORM, no chart library, stdlib sqlite3: `PROJECT_CONTEXT.md` §2, §10).

### 6.2 Key modules
- Repository layout (`README.md` "Repository layout"; `PROJECT_CONTEXT.md` §3).
- Seed script for the five demo patients and its idempotent, in-place update behaviour (`scripts/seed_demo_patients.py`).

### 6.3 Important algorithms (short code excerpts, 10–20 lines each)
- Hagen–Poiseuille resistance: `simulation/stentguard_sim/physics/resistance.py::poiseuille_resistance`, `baseline_and_stenosis_resistance`.
- Stent substitution: `simulation/stentguard_sim/physics/stent.py::apply_stent`.
- Healthy reference: `backend/app/services/healthy_reference.py::healthy_reference_config`.
- Status thresholds: `backend/app/services/comparison.py::status_for_pressure_drop_ratio`.
- Grouped stratified split with largest-remainder apportionment: `datasets/stentguard_datasets/splitting.py::assign_splits`, `_largest_remainder_counts`.
- Windowing: `datasets/stentguard_datasets/windowing.py::remove_warmup`, `window_time_series`.
- Model selection: `ml/stentguard_ml/training/model_selection.py::select_best_candidate`, `refit_winner_on_train_and_val`, `evaluate_refit_winner_on_test`.
- Progression plan: `backend/app/services/progression.py::build_progression_plan`.
- Trend with hysteresis: `backend/app/services/progression.py::compute_trend`.
- Frontend status-change detection: `frontend/src/hooks/useSessionTrace.ts` (one banner per status change).

---

## Chapter 7 — Testing

### 7.1 Testing strategy
- Tests mirror the source layout (`tests/{simulation,datasets,ml,backend,integration}/`); co-located `*.test.tsx` in the frontend (`PROJECT_CONTEXT.md` §3, §10; `docs/architecture.md` §15).
- Tools: pytest, pytest-asyncio, httpx `TestClient`, hypothesis; Vitest + Testing Library + jsdom.
- Mechanical enforcement tests: leakage, schema parity between Pydantic and TypeScript (`tests/backend/test_stream_frame_schema_parity.py`), `security.test.ts` (client never calls `POST /ml/predict`).

### 7.2 Test counts by area
- Table 7.1 (collected 2026-10-13): simulation 171, datasets 386, ml 304, backend 781, integration 50, scaffold 2 → 1,694 pytest; frontend 395 tests in 26 files; typecheck and production build clean.

### 7.3 Verification runs
- Table 7.3, each from a real run:
  - Patient E live stream 150 s through the real app (2026-10-13): 3,661 frames, first trend warning 20.6 s, status changes 24.6 s and 77.4 s, final value 120.6 s (`docs/demo_script.md` Part 4).
  - Rerun 90 s after the trend hysteresis fix: same times within 0.02 s, trend direction changes once (stable → rising at 20.61 s) instead of three times (commit `28dd78d`).
  - Hysteresis check: an oscillating rate changes the label 231 times without hysteresis, once with it (`tests/backend/test_progression_stream.py::test_trend_label_has_hysteresis_and_changes_at_most_once_for_a_rate_hovering_at_the_threshold`).
  - 120 s continuous-loop seam run (`docs/demo_script.md` Q12).
  - Medium dataset validation: 12 integrity checks (`datasets/stentguard_datasets/validation.py`; `docs/dataset_methodology.md` §12, §14).
  - Reproducibility: Python 3.12.3 record vs Python 3.11.9 environment give identical metrics (`docs/ml_methodology.md` §9; `docs/demo_script.md` Q9).

### 7.4 Sample test cases
- Table 7.2, 8–10 rows (ID, module, test function, input, expected, result = pass), drawn from:
  - `tests/simulation/test_geometry_and_resistance.py` (R_extra = 0 at 0% stenosis)
  - `tests/simulation/test_stent_effect.py` (residual = pre × (1 − effectiveness))
  - `tests/datasets/test_splitting.py` (a case never spans splits)
  - `tests/ml/test_model_selection.py` (test split never read during selection)
  - `tests/backend/test_healthy_reference_and_comparison.py` (status thresholds)
  - `tests/backend/test_seed_demo_patients_and_overview.py::test_overview_reports_the_physics_status_for_each_seeded_patient` (A–E statuses and ratios)
  - `tests/backend/test_progression_stream.py::test_patient_e_starts_within_range_and_crosses_both_thresholds_live`
  - `tests/backend/test_progression_stream.py::test_jump_at_a_step_switch_is_no_larger_than_the_largest_jump_inside_a_heartbeat`
  - `frontend/src/components/AlertBanner.test.tsx` (one banner per change, dismiss)
  - Exact function names to be copied from the files when the table is written.

---

## Chapter 8 — Results and Discussion

### 8.1 Model metrics
- Table 8.1 validation comparison: LogReg acc 0.554 / macro-F1 0.573; RF 0.859 / 0.860; GB 0.852 / 0.854 (`docs/ml_methodology.md` §6; `experiments/exp_0.1.0_random_forest_v1/metrics.json` `candidates_val_metrics`).
- Table 8.2 test metrics: accuracy 0.9225, macro precision 0.9280, macro recall 0.9237, macro-F1 0.9242, n = 387.
- Table 8.3 confusion matrix (rows true): healthy 75/21/0/0, mild 9/95/0/0, moderate 0/0/93/0, severe 0/0/0/94.
- Table 8.4 per-class precision / recall / F1, derived arithmetically from the committed confusion matrix (no per-class values are stored): healthy 0.893 / 0.781 / 0.833; mild 0.819 / 0.913 / 0.864; moderate 1.000 / 1.000 / 1.000; severe 1.000 / 1.000 / 1.000. Their means reproduce the stored macro precision 0.928 and recall 0.924.
- Fig. 8.1 feature importance (top: `velocity_stenosis_mean` 0.1756, `velocity_stenosis_max` 0.1439, `pressure_drop_total_mean` 0.1211) (`experiments/exp_0.1.0_random_forest_v1/plots/feature_importance.svg`).
- Fig. 8.2 calibration, with the in-sample caveat from `docs/ml_methodology.md` §7 stated in the caption.

### 8.2 The four-patient comparison
- Table 8.5 (Patients A–D, same 80% / 6 mm lesion, differ only in stent effectiveness), from `tests/backend/test_seed_demo_patients_and_overview.py` and `docs/demo_script.md` Parts 2–3:
  - A 0.95 → 4% narrowing, ratio 1.03, within healthy range, ML healthy (0.89)
  - B 0.85 → 12%, 1.10, deviating
  - C 0.60 → 32%, 1.55, deviating
  - D 0.30 → 56%, 4.85, significantly deviating, ML moderate (1.00), lumen area 19.4% of healthy, velocity at narrowing 5.17×
- Patient E's start (0.90 → 8%, 1.06, within healthy range) as a footnote row.
- Figs. 8.3–8.5 patient list, Patient A, Patient D screenshots.

### 8.3 Patient E timeline
- Table 8.6 from `docs/demo_script.md` Part 4 (2026-10-13 run).
- Figs. 8.6–8.9 Patient E at 00:10, 00:30 (first banner), 01:20 (second banner), 02:00 (holding), each with its comparison-panel companion.
- Trend estimate said 28 s at 63.8 s; the crossing came 13.6 s later because the sigmoid was still steepening (`docs/limitations.md` "Simulated progression limitations").

### 8.4 Discussion: the healthy/mild boundary
- All test error is healthy/mild confusion, 30 of 387 rows (`docs/ml_methodology.md` §6).
- Patient B (0.85, 12%) is classed healthy (≈ 0.68 confidence) though its label is mild (`docs/demo_script.md` Q5–Q6).
- Patient E: ML moves healthy → mild at 15.9% narrowing, a few points after the 10% label boundary; physics status changes at 10.3% (`docs/demo_script.md` Part 4).
- The UI's "Known limitation: the two methods near a class boundary" note and `ml_agrees_with_status` (`frontend/src/components/ComparisonPanel.tsx`; `backend/app/services/comparison.py`).
- LogReg's poor result as evidence of non-linear structure (1/r⁴) (`docs/demo_script.md` Q8).

---

## Chapter 9 — Limitations and Future Work

### 9.1 Limitations
- Summarise each section of `docs/limitations.md`: simulation, ML/data, validation/evaluation, API/backend, frontend, deployment, reproducibility, clinical layer, continuous monitoring, simulated progression, clinical/generalisation.
- Highest-impact items to state plainly: synthetic data only; 0D model, no CFD [13]; single split, one test number with no variance; in-sample calibration; in-memory session store lost on restart; no authentication; progression is a schedule, not biology.

### 9.2 Future work
- Only items the docs already name as future or out of scope:
  - Windkessel / compliance and Young–Tsai loss terms proposed in the draft (`docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §11 Eq. 2, Eq. 6; §44 "Advanced / future features") [2], [11].
  - Pressure-ratio regression, Task B (`docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §17).
  - Cross-validation and a held-out calibration set (`docs/limitations.md` validation section).
  - Persistent session store and authentication (`PROJECT_CONTEXT.md` §9).
  - Validation against real data before any clinical claim (`docs/limitations.md` "Clinical / generalization").

---

## Chapter 10 — Conclusion
- Restate objectives 1–5 (§1.4) against delivered evidence: Table 7.1 (tests), Tables 8.1–8.2 (metrics), Table 8.6 (live status changes).
- Close with the non-clinical statement.

---

## References
- `docs/report/references.md` (20 entries, IEEE style).

## Appendix A — API reference
- Full route table (Table A.1 = Table 4.1 with request bodies) from `docs/api.md` and `PROJECT_CONTEXT.md` §5.
- StreamFrame example JSON from `docs/api.md` (progression and trend blocks).

## Appendix B — Setup guide
- From `README.md` "Getting started" and `PROJECT_CONTEXT.md` §8: venv, `pip install`, `uvicorn backend.app.main:app --reload`, `npm install`, `npm run dev`, `python scripts/seed_demo_patients.py`.
- Regenerating data and model: `scripts/generate_dataset.py --size medium --seed 20260823 --write`, `scripts/train_baseline.py`.
- Running the tests: `pytest`, `npm test`, `npm run typecheck`, `npm run build`.
- Environment variables: `STENTGUARD_CORS_ORIGINS`, `STENTGUARD_LOG_LEVEL`, `VITE_API_BASE_URL` (`PROJECT_CONTEXT.md` §7).

## Appendix C — Demo script (optional)
- `docs/demo_script.md` Parts 1–5 and the Likely questions.
