# Source checklist — Chapters 1 to 3

Every number, citation, figure and table in `ch01_introduction.md`,
`ch02_literature_survey.md` and `ch03_system_requirements.md`, with the
original source it was taken from. Repository paths appear here and not in
the chapter text; Appendix D gives the section-level map.

Earlier drafts traced some facts to a working summary and to the live-demo
script. Each such fact has been re-traced below to the code, the methodology
documents, the experiment records or a measurement made for this report. The
working summary and the demo script are not sources for the report.

**Word counts.** One method for every chapter: whitespace-separated tokens in
prose and tables; headings, image lines, table rule rows and display equations
excluded; inline maths counted as one token.

| Chapter | Words |
|---|---|
| 1 — Introduction | 1,634 |
| 2 — Literature survey | 2,761 |
| 3 — System requirements | 1,381 |

The earlier checklist gave 2,973 words for Chapter 2. That figure used a
different count and is superseded.

## Chapter 1 — Introduction

### Numbers

| Value in text | Meaning | Original source |
|---|---|---|
| about 2 ms | one simulator call | Timing measured for this report on 2026-10-13: 1.4 to 2.1 ms per call (`docs/report/measurements/load_2026-10-13.md`, addendum; `docs/report/measurements/check_ch5_equations.py`) |
| 280 | simulation runs in the training dataset | `experiments/exp_0.1.0_medium_seed20260823/manifest.json` (`counts.total_runs`); regenerated in memory on 2026-10-13 with the same count |
| 1,694 | passing backend, simulation and ML tests | `pytest` run on 2026-10-13: 1694 passed |
| 395 | passing frontend tests | `npm test` run on 2026-10-13: 26 files, 395 tests passed |
| 2.0 mm, 40 mm, 6 mm | default vessel radius, vessel length, lesion length | `simulation/stentguard_sim/parameters.py` (defaults); `docs/mathematical_model.md` §6 |
| 0–9 %, 10–49 %, 50–69 %, 70–99 % | synthetic severity classes | `simulation/stentguard_sim/scenarios/presets.py` (`SEVERITY_CLASSES`); `docs/dataset_methodology.md` §3 |

### Citations

| Cited as | Reference entry | Claim it supports | Check |
|---|---|---|---|
| [1] | Gould, Lipscomb, Hamilton 1974 | coronary flow reserve as maximal over resting flow | verified against the publisher record (`docs/report/references.md`, verification log) |
| [3] | Pijls et al. 1996 | FFR as a pressure-wire index at maximal hyperaemia | checked against abstract (verification log) |
| [4] | Tonino et al. 2009 (FAME) | FFR-guided PCI improved outcomes over angiography | checked against abstract (verification log) |
| [5] | Dangas et al. 2010 | in-stent restenosis in the DES era; re-narrowing after the procedure | reference list entry |
| [6] | Byrne, Joner, Kastrati 2015 | ISR and stent thrombosis the two main causes of stent failure | verified against the record (verification log) |
| [10] | Shi, Lawford, Hose 2011 | lumped (0D) models represent a segment by lumped elements | reference list entry |
| [13] | Morris et al. 2016 | CFD needs meshing, boundary conditions and computing time | reference list entry |
| [14] | Taylor, Fonte, Min 2013 | CT-based FFR by CFD is a specialised pipeline | reference list entry |
| [15] | Itu et al. 2016 | ML trained on synthetic data used to approximate CFD-based FFR | checked against abstract (verification log) |

### Figures

| Item | File |
|---|---|
| Fig. 1.1 | `docs/report/figures/stentguard-coronary-flow-illustration.png` (copy of `docs/presentation_visuals/stentguard-coronary-flow-illustration.svg`) |
| Fig. 1.2 | `docs/report/figures/stentguard-vessel-scenarios.png` (copy of `docs/presentation_visuals/stentguard-vessel-scenarios.svg`) |

### Other facts

| Fact | Original source |
|---|---|
| Disclaimer shown permanently and attached to predictions | `frontend/src/components/DisclaimerBanner.tsx`; `backend/app/schemas/inference.py` (`NON_CLINICAL_DISCLAIMER`) |
| Non-goals of the problem | `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §4; `docs/mathematical_model.md` §5 |
| Original problem statement and goals | `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §2 and §3 |
| As-built system description | `docs/architecture.md` §1 |
| Objectives 1 to 6 and where each is implemented | `README.md` "What's implemented"; the module paths in Appendix D |
| Single split; test split evaluated once | `ml/stentguard_ml/training/model_selection.py`; `docs/ml_methodology.md` §4 and §6 |
| Sessions held in memory and lost on restart; patient records in SQLite | `backend/app/services/simulation_session.py` (in-memory store); `backend/app/core/db.py`; `docs/simulation_methodology.md` §4 |
| Progression is a prescribed schedule, not biology; time scale compressed | `backend/app/services/progression.py` (module docstring); `docs/limitations.md` ("Simulated progression limitations") |
| Test counts in Objective 6 | `pytest` and `npm test` runs of 2026-10-13 (see Numbers) |

## Chapter 2 — Literature survey

### Numbers

| Value in text | Meaning | Original source |
|---|---|---|
| 0.75 | FFR threshold of the Pijls et al. study | [3] (verification log) |
| 0.80 | FFR cut-off for stenting in the FAME arm | [4] (verification log) |
| 1.08, 3.25 | pressure-drop ratio thresholds | `backend/app/services/comparison.py` (`WITHIN_HEALTHY_RANGE_MAX_RATIO`, `DEVIATING_MAX_RATIO`) |
| 0.47 mmHg | healthy-vessel peak pressure drop | Equations (5.1) to (5.7), recomputed by `docs/report/measurements/check_ch5_equations.py`: 0.468 mmHg |
| 2.27 mmHg | peak pressure drop at 56 % residual narrowing | `check_ch5_equations.py`: 2.271 mmHg |
| 1.8 mmHg | difference in inlet pressure at the peak | `check_ch5_equations.py`: 1.80 mmHg |
| about 3 % | 1.8 mmHg as a share of 60 mmHg | arithmetic: 1.8 / 60 |
| 60 mmHg | reference (outlet) pressure | `simulation/stentguard_sim/parameters.py` (`reference_pressure_mmhg`) |
| 56 % | residual narrowing of Patient D | arithmetic: 80 × (1 − 0.30); `scripts/seed_demo_patients.py` (stent effectiveness 0.30, lesion 80 %) |
| two minutes (120 s) | duration of the simulated progression | `scripts/seed_demo_patients.py` (Patient E, `progression_duration_s = 120`) |
| about 2 ms | one simulator call | see Chapter 1 |
| 17 | model features | `ml/stentguard_ml/features/loader.py` (`MODEL_FEATURE_COLUMNS`, 17 entries, counted on 2026-10-13) |
| 0.860, 0.854, 0.573 | validation macro-F1: RF, GB, LogReg | `experiments/exp_0.1.0_random_forest_v1/metrics.json` (`candidates_val_metrics.*.macro_f1`: 0.8597, 0.8539, 0.5727) |
| 0.9225 | test accuracy of the refit Random Forest | `metrics.json` (`final_test_metrics.accuracy` = 0.92248) |
| 0.9242 | test macro-F1 | `metrics.json` (`final_test_metrics.macro_f1` = 0.92424) |
| 387 | test windows | `metrics.json` (`final_test_metrics.n_samples`) |
| 30 | misclassified test windows | `metrics.json` (`confusion_matrix`: 21 + 9 off-diagonal in the healthy and mild rows) |
| 10 % | boundary between healthy and mild | `simulation/stentguard_sim/scenarios/presets.py` (`SEVERITY_CLASSES`) |
| 12 % | residual narrowing of Patient B | arithmetic: 80 × (1 − 0.85); `scripts/seed_demo_patients.py` |
| 2-heartbeat window | feature window length | `datasets/stentguard_datasets/windowing.py` (`DEFAULT_WINDOW_CYCLES = 2.0`) |
| 300 trees | Random Forest size | `ml/stentguard_ml/training/random_forest.py` (`N_ESTIMATORS = 300`) |
| 25 Hz | stream frame rate | `backend/app/services/simulation_stream.py` (`BACKEND_EMIT_HZ = 25.0`) |
| 1:1 | simulated to wall-clock time ratio | `backend/app/services/simulation_stream.py` (module docstring); `docs/simulation_methodology.md` §5 |
| one year | follow-up of the FAME trial composite | [4] (reference abstract) |

### Citations

| Cited as | Reference entry | Claim it supports |
|---|---|---|
| [1] | Gould et al. 1974 | coronary flow reserve as maximal over resting flow |
| [2] | Young and Tsai 1973 | viscous and expansion components of the pressure loss |
| [3] | Pijls et al. 1996 | FFR definition, measurement during hyperaemia, 0.75 threshold |
| [4] | Tonino et al. 2009 | FAME design, 0.80 threshold, outcome reduction |
| [5], [6] | Dangas et al. 2010; Byrne et al. 2015 | restenosis develops over months after the procedure |
| [7], [8] | Fung 1997; Nichols et al. 2011 | textbook support for the Hagen–Poiseuille assumptions and for order-of-magnitude values |
| [9] | Sutera and Skalak 1993 | history of Poiseuille's law |
| [10], [11], [12] | Shi et al. 2011; Westerhof et al. 2009; Formaggia et al. 2009 | reduced-order models; Windkessel; mathematical framework |
| [13], [14] | Morris et al. 2016; Taylor et al. 2013 | CFD in cardiovascular medicine; CT-based FFR by CFD |
| [15] | Itu et al. 2016 | ML surrogate for FFR trained on simulated anatomies |
| [16] | Breiman 2001 | Random Forest and its convergence and error estimates |
| [17] | Pedregosa et al. 2011 | scikit-learn implementations |
| [18] | Brier 1950 | Brier score |
| [19], [20] | FastAPI; React (web references) | framework purpose and versions; access dates still to be filled |

The claims about the cited papers were checked against the verification log in
`docs/report/references.md`; that log records which details were checked.

### Figures and tables

| Item | Source |
|---|---|
| Table 2.1 | Comparison of approaches. Cells come from the cited references, `docs/simulation_methodology.md` §5, `docs/architecture.md` §18 and `docs/limitations.md`. The hedged wording was kept unchanged. |

### Other facts

| Fact | Original source |
|---|---|
| Stent effect is a single scalar, residual = pre × (1 − effectiveness) | `simulation/stentguard_sim/physics/stent.py` (`apply_stent`); `docs/mathematical_model.md` §3 |
| Healthy and lesion resistances use one formula family | `simulation/stentguard_sim/physics/resistance.py`; `docs/mathematical_model.md` §3 |
| Algebraic model; no ODE; no Windkessel; Windkessel and Young–Tsai terms proposed but not implemented | `docs/mathematical_model.md` §1; `docs/architecture.md` §16 A; `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §11 |
| Not CFD; the narrowed vessel drawing is a two-dimensional rendering | `docs/architecture.md` §17 and §18 |
| Candidates fixed in advance; selection on validation only; Brier score and reliability curves in-sample | `docs/ml_methodology.md` §5 to §7; `ml/stentguard_ml/training/model_selection.py` |
| Confidence is a vote share, not a calibrated probability | `docs/ml_methodology.md` §7 |
| Leakage controls: metadata kept apart; split by case | `datasets/stentguard_datasets/features.py` (`_finalize_record`); `datasets/stentguard_datasets/validation.py` (`check_leakage_columns`); `docs/dataset_methodology.md` §8, §10 |
| Patient B is classed healthy though its label is mild | `experiments/exp_0.1.0_random_forest_v1/metrics.json` (confusion matrix); patient values from the seeding script |
| The stream is not a live computation; it replays a cached trajectory | `docs/simulation_methodology.md` §4 and §5 |

## Chapter 3 — System requirements

### Numbers

| Value in text | Meaning | Original source |
|---|---|---|
| 12th-generation Intel Core i5-1235U; 10 cores, 12 threads | processor | `docs/report/measurements/load_2026-10-13.md` (machine table, read from the operating system) |
| 7.7 GB | memory reported by the operating system | load record, machine table |
| build 10.0.26200 | Windows build | load record, machine table |
| 1.4 to 2.1 ms | one simulator call | load record, addendum (six batches of 300 calls, two runs of `check_ch5_equations.py`) |
| 0.128 s; 0.309 s | start route for Patient E, first and second run | load record, first-run and second-run tables (`measure_load.py`) |
| 0.27 to 0.33 s | progression-plan build alone | load record, addendum (six repeats) |
| 743 and 747 frames; 24.7 and 24.8 frames/s | frames delivered in about 30 s | load record, first and second runs |
| 3.3 s (11 %) and 7.2 s (24 %) | CPU time while streaming | load record, first and second runs |
| 248 MB and 247 MB | peak working set | load record, first and second runs |
| 478 MB; 94 MB; 34 MB; about 606 MB | disk footprint of the environment, frontend packages, working tree and total | load record, disk footprint table |
| 1 GB; 4 GB; dual-core | minimum requirement | **Estimate**, derived from the measured figures above, not tested on a machine of this specification (stated as an estimate in the chapter) |
| 3.11.9 | Python version used | load record (machine table); `docs/ml_methodology.md` §9 |
| 24.11.1 / 11.6.2 | Node.js and npm versions on which the frontend tests passed | `node -v` and `npm -v` on 2026-10-13; `npm test` passed on these versions |
| 0.141.1, 0.52.4, 2.13.5, 2.15.0, 1.9.1, 2.4.6, 25.0.1, 1.6.0, 6.0.3 | pinned Python package versions | `requirements-lock.txt` |
| 9.1.1, 1.4.0, 0.28.1, 6.168.0 | pinned test package versions | `requirements-lock.txt` |
| ≥ 3.11, ≥ 0.110, ≥ 0.27, ≥ 2.6, ≥ 2.2, ≥ 1.4, ≥ 1.26, ≥ 15.0, ≥ 1.3, ≥ 6.0, ≥ 8.0, ≥ 0.23, ≥ 0.27, ≥ 6.98 | minimum Python versions | `pyproject.toml` |
| ^18.3.1, ^5.5.3, ^5.4.0, ^2.1.8, ^16.0.1, ^25.0.1 | frontend minimum ranges | `frontend/package.json` |
| 18.3.1, 5.9.3, 5.4.21, 2.1.9, 16.3.2, 25.0.1 | installed frontend versions | `frontend/node_modules/*/package.json`, read on 2026-10-13 |
| 39 routes (37 HTTP, 2 WebSocket) | route count | application's registered routes, listed on 2026-10-13 from the OpenAPI schema and the WebSocket router (`backend/app/main.py`; `backend/app/api/*.py`) |
| 1,694; 395 | test counts | `pytest` and `npm test` runs of 2026-10-13 |
| 25 Hz; 40 ms | emit rate and interval | `backend/app/services/simulation_stream.py` (`BACKEND_EMIT_HZ`) |
| 1 percentage point | largest step | `backend/app/services/progression.py` (`MAX_STEP_PP`) |
| about 15 % | largest switch jump as a share of the largest in-beat jump | `docs/report/measurements/switch_jump.py`; load record addendum: 0.041 / 0.276 mmHg = 0.148; 0.019 / 0.123 m/s = 0.152. The demo script's 16 % came from rounded figures; the measured value is used here |
| 0.001 and 0.0005 per s | trend enter and exit rates | `backend/app/services/progression.py` (`TREND_ENTER_RATE_PER_S`, `TREND_EXIT_RATE_PER_S`) |
| 1.0 s | measurement interval | `backend/app/services/simulation_stream.py` (`MEASUREMENT_RECORD_INTERVAL_S`) |
| 400 points | trace bound | `frontend/src/hooks/useSessionTrace.ts` (`MAX_TRACE_POINTS`) |
| 3.12.3 | second Python version said to give identical metrics | `docs/ml_methodology.md` §9 and `experiments/exp_0.1.0_random_forest_v1/manifest.json`; documented, not re-run for this report |
| seven | demonstration patients | `scripts/seed_demo_patients.py` (`DEMO_PATIENTS`) |

### Tests named in Chapter 3

| Test | File |
|---|---|
| Hysteresis: the label changes at most once for a rate hovering at the threshold | `tests/backend/test_progression_stream.py` (`test_trend_label_has_hysteresis_and_changes_at_most_once_for_a_rate_hovering_at_the_threshold`) |
| Switch jump no larger than the largest jump inside a beat | `tests/backend/test_progression_stream.py` (`test_jump_at_a_step_switch_is_no_larger_than_the_largest_jump_inside_a_heartbeat`) |
| StreamFrame schema matches the frontend | `tests/backend/test_stream_frame_schema_parity.py` |
| Alert banners carry the alert role | `frontend/src/components/AlertBanner.tsx` (the attribute) |

### Other facts

| Fact | Original source |
|---|---|
| Frontend uses no charting, state or CSS framework; charts are inline SVG; vessel drawn on a 2D canvas | `frontend/package.json` (no such dependency); `frontend/src/components/MetricsPanel.tsx`; `frontend/src/components/VesselCanvas.tsx` |
| Database accessed through the standard library, without an ORM | `backend/app/core/db.py` |
| Disclaimer is one constant, attached to prediction responses | `backend/app/schemas/inference.py` (`NON_CLINICAL_DISCLAIMER`) |
| Stream ends on disconnect; whole cycles are repeated | `backend/app/services/simulation_stream.py` (module docstring); `docs/simulation_methodology.md` §5 |
| At most one measurement per simulated second; predictions on change | `backend/app/services/simulation_stream.py` |
| Leakage check raises an error | `datasets/stentguard_datasets/validation.py` (`check_leakage_columns`) |
| Seeded sampling and deterministic splits; experiment records with hashes | `datasets/stentguard_datasets/sampling.py`; `datasets/stentguard_datasets/splitting.py`; `docs/dataset_methodology.md` §11 |
