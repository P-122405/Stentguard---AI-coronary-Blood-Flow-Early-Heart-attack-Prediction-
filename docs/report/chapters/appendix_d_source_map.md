# Appendix D — Source map

This appendix records, for each section of the report, the repository files that implement it or document it. The chapter text refers to this appendix in place of file paths. Paths are relative to the repository root. Files under `docs/report/` belong to the report itself, and the rest belong to the software.

*Table D.1 Report sections and the repository files that implement or document them.*

| Report section | Repository files |
|---|---|
| 1.1 Background | `frontend/src/components/DisclaimerBanner.tsx`; `docs/presentation_visuals/stentguard-coronary-flow-illustration.svg`; `docs/presentation_visuals/stentguard-vessel-scenarios.svg` |
| 1.2 Motivation | `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §2 and §3; `docs/architecture.md` §1; `docs/report/measurements/load_2026-10-13.md`; `docs/report/measurements/check_ch5_equations.py` |
| 1.3 Problem statement | `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §4 and §6; `docs/mathematical_model.md` §5 |
| 1.4 Objectives | `README.md` "What's implemented"; `simulation/stentguard_sim/`; `datasets/stentguard_datasets/`; `ml/stentguard_ml/training/model_selection.py`; `backend/app/services/simulation_stream.py`, `healthy_reference.py`, `comparison.py`, `progression.py`; `frontend/src/`; `tests/` |
| 1.5 Scope | `docs/mathematical_model.md` §4 and §6; `docs/dataset_methodology.md` §3; `docs/limitations.md`; `backend/app/core/db.py` |
| 2.1 Stenosis and restenosis | `simulation/stentguard_sim/physics/stent.py`; `docs/mathematical_model.md` §3; `docs/limitations.md` ("Simulated progression limitations"); `backend/app/services/comparison.py`; `docs/report/references.md` [1]–[6] |
| 2.2 Reduced-order models and CFD | `docs/mathematical_model.md` §1, §3, §4; `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §11 (equations 2 and 6); `docs/architecture.md` §16 A, §17, §18; `docs/report/references.md` [7]–[14] |
| 2.3 Machine learning | `docs/ml_methodology.md` §1, §3, §5, §6, §7; `docs/dataset_methodology.md` §3, §8, §10; `docs/limitations.md`; `docs/report/references.md` [15]–[18] |
| 2.4 Existing tools | `docs/architecture.md` §18 ("Claims audit"); `docs/simulation_methodology.md` §5 |
| 2.5 Research gap | `docs/architecture.md` §18; `docs/limitations.md`; `docs/report/chapters/ch02_literature_survey.md` |
| 3.1 Hardware | `docs/report/measurements/load_2026-10-13.md` (machine table, disk footprint, addenda); `docs/report/measurements/measure_load.py`; `docs/report/measurements/check_ch5_equations.py` and its recorded output `check_ch5_equations_2026-10-13.txt`; `docs/report/measurements/switch_jump.py` |
| 3.2 Software | `pyproject.toml`; `requirements-lock.txt`; `frontend/package.json`; installed frontend packages under `frontend/node_modules/`; `README.md` "Getting started" and "Testing" |
| 3.3 Functional requirements | `backend/app/main.py`; `backend/app/api/*.py`; `frontend/src/components/*.tsx`; `frontend/src/hooks/*.ts`; `scripts/seed_demo_patients.py` |
| 3.4 Non-functional requirements | `backend/app/schemas/inference.py` (`NON_CLINICAL_DISCLAIMER`); `backend/app/services/simulation_stream.py` (`BACKEND_EMIT_HZ`, `MEASUREMENT_RECORD_INTERVAL_S`); `backend/app/services/progression.py` (`MAX_STEP_PP`); `frontend/src/hooks/useSessionTrace.ts`; `frontend/src/components/AlertBanner.tsx`; `datasets/stentguard_datasets/validation.py`; `docs/simulation_methodology.md` §5; `docs/dataset_methodology.md` §8 and §11; `docs/ml_methodology.md` §9 |
| 4.1 System architecture | `docs/architecture.md` §1, §3, §5, §6, §12; `docs/report/figures/src/architecture_detailed.svg`; `docs/presentation_visuals/stentguard-architecture.svg` |
| 4.2 Module design | `simulation/stentguard_sim/`; `datasets/stentguard_datasets/`; `ml/stentguard_ml/`; `backend/app/`; `frontend/src/`; `backend/app/services/simulation_session.py` (`get_session_store`); `backend/app/core/db.py` (`get_connection`); `backend/app/services/inference.py` (`get_inference_service`) |
| 4.3 Data flow | `docs/report/figures/src/data_flow_monitoring.svg`; `docs/architecture.md` §11; `docs/simulation_methodology.md` §4–§6; `backend/app/services/simulation_stream.py`; `backend/app/services/clinical_scenario.py`; `backend/app/services/monitoring_repository.py`; `backend/app/schemas/monitoring.py` |
| 4.4 Database design | `backend/app/core/db.py`; `backend/app/services/monitoring_repository.py`; `backend/app/services/simulation_stream.py` (write throttling); `frontend/src/hooks/useSessionTrace.ts`; `frontend/src/hooks/useMetricsHistory.ts` |
| 4.5 API design | `backend/app/api/*.py`; `backend/app/schemas/simulation.py` (`StreamFrame`, `StreamControlMessage`); `backend/app/services/simulation_stream.py` (close codes); `docs/api.md` |
| 4.6 Frontend design | `frontend/src/App.tsx`; `frontend/src/components/SimulationPanel.tsx`, `PatientList.tsx`, `VesselCanvas.tsx`, `MetricsPanel.tsx`, `ComparisonPanel.tsx`, `AlertBanner.tsx`, `MLPredictionPanel.tsx`, `StatusOverview.tsx`, `ward/WardView.tsx`, `ward/WardTile.tsx`; `frontend/src/components/core/*.tsx`; `frontend/src/alarms/alarmRules.ts`, `alarmSound.ts`; `frontend/src/viz/bloodFlow.ts`; `frontend/src/hooks/useSimulation.ts`, `useSimulationStream.ts`, `useSessionTrace.ts`, `useMetricsHistory.ts`; `frontend/src/index.css` (design tokens and themes); `frontend/package.json`; screenshots `docs/report/figures/fig_dark_patient_e_0120.png`, `fig_error_patient_list_retry.png` |
| 4.2.4 Session runner and ward service | `backend/app/services/simulation_stream.py` (`SessionRunner`); `backend/app/services/ward.py` (`WardMonitor`, `AlarmEngine`); `backend/app/api/ward.py`; `backend/app/schemas/ward.py` |
| 5.7 Blood-flow visualisation | `frontend/src/viz/bloodFlow.ts` (`velocityMmPerS`, `FLOW_TIME_SCALE`, `PARTICLE_COUNT`, `MAX_LATERAL`); `frontend/src/components/VesselCanvas.tsx` (flow layer and reduced-motion chevrons); `frontend/src/viz/bloodFlow.test.ts`; screenshot `docs/report/figures/fig_blood_flow_patient_d.png` |
| 5.8 Alarm logic | `backend/app/services/ward.py` (module docstring; `AlarmEngine.update`); `frontend/src/alarms/alarmRules.ts`; `frontend/src/alarms/alarmSound.ts`; `frontend/src/components/ward/WardView.tsx`; `tests/backend/test_ward.py` |
| 6.3.11 Batched classifier scoring (Listing 6.12) | `backend/app/services/ml_batch.py` (`MLBatcher`, `_score_rows`); `backend/app/services/inference.py` (`predict_many`); `backend/app/services/simulation_stream.py` (`_ward_ml_score`, `_ward_progression_score`) |
| 6.3.12 Session runner publish loop (Listing 6.13) | `backend/app/services/simulation_stream.py` (`SessionRunner._run`, `_publish`) |
| 6.3.13 Alarm engine transitions (Listing 6.14) | `backend/app/services/ward.py` (`AlarmEngine.update`, `_raise`, `_clear`) |
| 7.4 Ward and batching tests | `tests/backend/test_ward.py`; `tests/backend/test_ml_batch.py`; `tests/backend/test_ward_schema_parity.py`; `frontend/src/components/ward/WardView.test.tsx`; `frontend/src/alarms/alarmRules.test.ts`; `frontend/src/alarms/alarmSound.test.ts` |
| 7.3 Accessibility and layout runs | `scripts/ui/capture.ts` (layout check and axe scan, `--axe true`); `scripts/ui/ward-capture.ts` (ward screens and axe scan) |
| 8.4 Ward results | `docs/report/measurements/ward_measure_120s.py` (load and gap measurement); `ward_measure_120s_baseline.json`, `ward_measure_120s_batched.json`; the alarm times in the events table of a 120 s ward run; screenshots `fig_ward_30s_seven_patients.png`, `fig_ward_critical_unacknowledged.png`, `fig_ward_acknowledged.png` |
| 5.1 Physics model | `simulation/stentguard_sim/parameters.py`; `simulation/stentguard_sim/physics/geometry.py`, `resistance.py`, `waveform.py`, `stent.py`; `simulation/stentguard_sim/solver.py`; `simulation/stentguard_sim/units.py`; `docs/mathematical_model.md` §3–§6 and §10; `docs/presentation_visuals/stentguard-vessel-scenarios.svg`; `docs/report/measurements/check_ch5_equations.py` |
| 5.2 Dataset generation | `datasets/stentguard_datasets/sampling.py`, `windowing.py`, `features.py`, `splitting.py`, `validation.py`, `manifest.py`, `schema.py`; `scripts/generate_dataset.py`; `experiments/exp_0.1.0_medium_seed20260823/manifest.json`; `docs/dataset_methodology.md` §3–§14; `docs/presentation_visuals/stentguard-methodology.svg` (Fig. 5.1); `docs/presentation_visuals/stentguard-vessel-flow-closeup.svg` (Fig. 5.2) |
| 5.3 ML pipeline | `ml/stentguard_ml/features/loader.py` (`MODEL_FEATURE_COLUMNS`); `ml/stentguard_ml/training/baseline.py`, `random_forest.py`, `gradient_boosting.py`, `model_selection.py`; `ml/stentguard_ml/evaluation/importance.py`, `calibration.py`; `ml/stentguard_ml/persistence.py`; `experiments/exp_0.1.0_random_forest_v1/metrics.json`; `docs/ml_methodology.md` §3–§7 |
| 5.4 Healthy reference and comparison | `backend/app/services/healthy_reference.py`; `backend/app/services/comparison.py` (`status_for_pressure_drop_ratio`, thresholds and module docstring); `docs/mathematical_model.md` §3, §4 and §7 |
| 5.5 Continuous streaming | `backend/app/services/simulation_stream.py` (`compute_loop_segment`, `stream_position`, `ml_window_position`, disconnect handling); `backend/app/services/simulation_session.py`; `docs/simulation_methodology.md` §4–§6; `docs/api.md` (WebSocket section) |
| 5.6 Progression model | `backend/app/services/progression.py` (schedule, plan, trend, hysteresis); `backend/app/services/simulation_stream.py` (`TREND_WARNING_S`); `scripts/seed_demo_patients.py` (Patient E settings); `simulation/stentguard_sim/physics/stent.py`; `tests/backend/test_progression_stream.py`; `docs/limitations.md` ("Simulated progression limitations"); `docs/report/measurements/switch_jump.py` |
| 6.1 Technologies | `pyproject.toml`; `requirements-lock.txt`; `frontend/package.json`; `frontend/node_modules/` (installed versions) |
| 6.2 Repository layout and seeding | `README.md` "Repository layout"; `scripts/seed_demo_patients.py` (`DEMO_PATIENTS`, seeding function) |
| 6.3.1 Hagen–Poiseuille resistance (Listing 6.2) | `simulation/stentguard_sim/physics/resistance.py` |
| 6.3.2 Stent substitution (Listing 6.3) | `simulation/stentguard_sim/physics/stent.py` |
| 6.3.3 Healthy reference (Listing 6.4) | `backend/app/services/healthy_reference.py` |
| 6.3.4 Status thresholds (Listing 6.5) | `backend/app/services/comparison.py` |
| 6.3.5 Grouped stratified split (Listing 6.6) | `datasets/stentguard_datasets/splitting.py` |
| 6.3.6 Windowing (Listing 6.7) | `datasets/stentguard_datasets/windowing.py` |
| 6.3.7 Model selection and refit (Listing 6.8) | `ml/stentguard_ml/training/model_selection.py` |
| 6.3.8 Progression plan (Listing 6.9) | `backend/app/services/progression.py` |
| 6.3.9 Trend with hysteresis (Listing 6.10) | `backend/app/services/progression.py` |
| 6.3.10 Frontend status-change detection (Listing 6.11) | `frontend/src/hooks/useSessionTrace.ts` |
| 7.1 Testing strategy | `tests/simulation/`, `tests/datasets/`, `tests/ml/`, `tests/backend/`, `tests/integration/`; `frontend/src/**/*.test.ts(x)`; `frontend/src/testUtils/`; `tests/backend/test_stream_frame_schema_parity.py`; `frontend/src/security.test.ts`; `tests/datasets/test_generate_dataset.py`; `tests/ml/test_model_selection.py` |
| 7.2 Test counts | collected on 2026-10-13 from `tests/` (pytest collection) and `frontend/src/` (Vitest run) |
| 7.3 Verification runs | `docs/report/measurements/check_ch5_equations.py` and its output; `docs/report/measurements/demo_stream_run.py`; `docs/report/measurements/switch_jump.py`; `docs/report/measurements/measure_load.py` |
| 7.4 Sample test cases | `tests/simulation/test_geometry_and_resistance.py`; `tests/simulation/test_stent_effect.py`; `tests/datasets/test_splitting.py`; `tests/ml/test_model_selection.py`; `tests/backend/test_healthy_reference_and_comparison.py`; `tests/backend/test_seed_demo_patients_and_overview.py`; `tests/backend/test_progression_stream.py`; `tests/backend/test_simulation_stream.py`; `frontend/src/components/AlertBanner.test.tsx` |
| 8.1 Model metrics | `experiments/exp_0.1.0_random_forest_v1/metrics.json` (candidates, test metrics, confusion matrix, feature importance, calibration); `docs/report/figures/ml_feature_importance.png` and `ml_calibration.png` (copies of the experiment plots) |
| 8.2 Four-patient comparison | `scripts/seed_demo_patients.py`; `docs/report/measurements/demo_stream_run.py` (patients A to D); screenshots `docs/report/figures/fig_01_patient_list.png`, `fig_02_patient_a_monitoring.png`, `fig_02b_patient_a_monitoring_comparison.png`, `fig_03_patient_d_monitoring.png`, `fig_03b_patient_d_monitoring_comparison.png` |
| 8.3 Patient E timeline | `docs/report/measurements/demo_stream_run.py` (150 s run); screenshots `fig_04_patient_e_0010.png`, `fig_04b_patient_e_0010_comparison.png`, `fig_05_patient_e_0030_first_banner.png`, `fig_05b_patient_e_0030_first_banner_comparison.png`, `fig_06_patient_e_0120_second_banner.png`, `fig_06b_patient_e_0120_second_banner_comparison.png`, `fig_07_patient_e_0200_holding.png`, `fig_07b_patient_e_0200_holding_comparison.png` (captured 16 October 2026); `backend/app/services/progression.py` |
| Appendix B Setup | `start.bat`; `start.sh`; `.gitattributes`; `scripts/generate_dataset.py`; `scripts/train_baseline.py`; `scripts/seed_demo_patients.py`; `backend/app/core/settings.py` (environment variables); `frontend/src/api/client.ts` (`resolveApiBaseUrl`) |
| Single-origin serving (Appendix B, Chapter 4.1) | `backend/app/api/frontend.py` (`register_frontend`); `backend/app/main.py`; `tests/backend/test_frontend_serving.py`; `frontend/src/api/baseUrl.test.ts` |
| 8.5 Boundary discussion | `frontend/src/components/ComparisonPanel.tsx` (disagreement note and limitation note); `backend/app/services/comparison.py` (`ml_agrees_with_status`, `STATUS_FOR_ML_CLASS`); `experiments/exp_0.1.0_random_forest_v1/metrics.json` |
| References | `docs/report/references.md` |
| Figures and tables | `docs/report/figures_and_tables.md` |

*Table D.2 Measurement and check records used in the report.*

| Record | Contents |
|---|---|
| `docs/report/measurements/load_2026-10-13.md` | Machine, measured streaming load (two runs), simulator timing, progression-plan timing, disk footprint, switch jump |
| `docs/report/measurements/measure_load.py` | Script for the streaming load: start time, frame rate, CPU time, peak memory |
| `docs/report/measurements/check_ch5_equations.py` | Independent check of the Chapter 5 equations and the derived numbers against the code |
| `docs/report/measurements/check_ch5_equations_2026-10-13.txt` | Recorded output of the equation check on 2026-10-13 |
| `docs/report/measurements/switch_jump.py` | Largest jump at a progression switch against the largest jump inside a beat |
| `docs/report/measurements/demo_stream_run.py` | Streams one seeded demonstration patient through the application and records frames, events and predictions (Chapters 7 and 8) |
| `docs/report/measurements/capture_frame.py` | Captures one real StreamFrame, used for the API reference example |
| `docs/report/measurements/ward_reference_run.py`; `ward_reference_300s.json` | The reference ward run of 16 October 2026: seven patients for 300 s, Patient D's critical alarm acknowledged at 60 s, the alarm timeline read from the events table, the processor load and the prediction gaps (Section 8.4.1; Table 8.7) |
| `docs/report/measurements/ward_measure_120s.py` | Runs the ward with seven patients and one viewer for 120 s and records processor time, windows scored per patient, and the gaps between predictions (Section 8.4.3) |
| `docs/report/measurements/ward_measure_120s_baseline.json`, `ward_measure_120s_baseline_run2.json` | Results of the script on the code before batching (runs 1 and 2 of Table 8.8) |
| `docs/report/measurements/ward_measure_120s_batched.json`, `ward_measure_120s_batched_run2.json` | Results of the script on the code after batching (runs 3 and 4 of Table 8.8) |
