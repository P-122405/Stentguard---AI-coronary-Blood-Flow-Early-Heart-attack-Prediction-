# Source checklist — Chapters 4 and 5

Every number, equation, citation, figure and table in `ch04_system_design.md`
and `ch05_methodology.md`, with its original source. Section references
such as "Section 5.5" are cross-references, not data, and are not listed.

**Verification run.** `docs/report/measurements/check_ch5_equations.py` was run
on 2026-10-13 from the repository root with the project's own environment.
Its output is saved as `docs/report/measurements/check_ch5_equations_2026-10-13.txt`:
**76 checks passed, 0 failed.** Each equation below names the check that
exercises it. Where a check is a reading of the code rather than an execution,
the entry says so.

**Word counts** (same method as Chapters 1 to 3):

| Chapter | Total | Prose | Tables |
|---|---|---|---|
| 4 — System design | 3,433 | 2,792 | 641 |
| 5 — Methodology | 4,519 | 4,084 | 435 |

Target lengths were about 2,500 words for Chapter 4 and about 3,500 for
Chapter 5. Chapter 4's prose is close to its target. Chapter 5's prose is about
17 % above its target; the length comes from the equation definitions and the
trend and progression sections.

## Equations (Chapter 5)

| No. | Equation | Code | Verified by |
|---|---|---|---|
| (5.1) | $A = \pi r^2$ | `simulation/stentguard_sim/physics/geometry.py` (`cross_sectional_area`) | trajectory check: velocities `(5.9)` use it; PASS |
| (5.2) | $r_{\mathrm{eff}} = r_0(1 - s/100)$ | `physics/geometry.py` (`effective_radius`) | PASS "(5.2) r_eff == r0 at s=0"; area ratio 19.36 % for Patient D |
| (5.3) | $R_{\mathrm{base}} = 8\eta L/(\pi r_0^4)$ | `physics/resistance.py` (`poiseuille_resistance`) | $R_{\mathrm{base}} = 2.2282\times10^{7}$ Pa·s/m³ from the formula; healthy peak 0.468 mmHg |
| (5.4) | $R_{\mathrm{extra}} = (8\eta L_s/\pi)(1/r_{\mathrm{eff}}^4 - 1/r_0^4)$ | `physics/resistance.py` (`baseline_and_stenosis_resistance`) | PASS "(5.4) R_extra exactly 0 at s=0" |
| (5.5) | $R_{\mathrm{total}} = R_{\mathrm{base}} + R_{\mathrm{extra}}$ | `solver.py` (`run_simulation`) | PASS trajectory check over eight scenarios |
| (5.6) | $Q(t) = \bar Q(1 + \alpha\sin(2\pi t/T))$, $T = 60/\mathrm{HR}$ | `physics/waveform.py` (`flow_waveform`); `units.py` (`bpm_to_period_s`) | PASS "(5.6)–(5.9) flow ... match formulas"; largest relative deviation 2.2×10⁻¹⁶ |
| (5.7) | $\Delta P(t) = Q(t)\,R_{\mathrm{total}}$ | `solver.py` | PASS; largest deviation 0.0 mmHg (total, baseline and extra) |
| (5.8) | $P_{\mathrm{in}}(t) = P_{\mathrm{ref}} + \Delta P(t)$ | `solver.py` | PASS; largest deviation 1.8×10⁻¹² mmHg |
| (5.9) | $v_0 = Q/A(r_0)$, $v_{\mathrm{s}} = Q/A(r_{\mathrm{eff}})$ | `solver.py` | PASS; largest deviation 0.0 |
| (5.10) | $s_{\mathrm{res}} = s_{\mathrm{pre}}(1 - e)$ | `simulation/stentguard_sim/physics/stent.py` (`apply_stent`) | PASS × 15 parameter pairs |
| (5.11) | $\mathrm{PI} = (\max x - \min x)/\bar x$ | `datasets/stentguard_datasets/features.py` (`_pulsatility_index`) | PASS; largest error 6.7×10⁻¹⁶ over 200 random signals |
| (5.12) | $c_k = \lfloor n f_k\rfloor + \mathbf{1}[k \in \mathcal{R}]$ | `datasets/stentguard_datasets/splitting.py` (`_largest_remainder_counts`) | PASS for every $n$ from 0 to 599 |
| (5.13) | $F_1^{\mathrm{macro}} = \frac{1}{K}\sum_c 2P_cR_c/(P_c+R_c)$ | `ml/stentguard_ml/evaluation/metrics.py` (`precision_recall_fscore_support`, `average="macro"`) | PASS: library value equals the formula on 300 random labels |
| (5.14) | $c^* = \arg\max_c (F_1^{\mathrm{macro}}, \mathrm{Acc})$ | `ml/stentguard_ml/training/model_selection.py` (`_pick_winner`) | PASS × 3: highest macro-F1; full tie to the earlier candidate; equal macro-F1 broken by accuracy |
| (5.15) | $f^* = \mathrm{fit}(c^*, \mathcal{D}_{\mathrm{train}}\cup\mathcal{D}_{\mathrm{val}})$ | `model_selection.py` (`refit_winner_on_train_and_val`) | Checked by reading the code; the refit test `test_refit_winner_fits_on_train_plus_val_combined_row_count` in `tests/ml/test_model_selection.py` passed in the 1,694-test run |
| (5.16) | $M_{\mathrm{test}} = \mathrm{eval}(f^*, \mathcal{D}_{\mathrm{test}})$ | `model_selection.py` (`evaluate_refit_winner_on_test`) | Checked by reading the code; `test_evaluate_refit_winner_on_test_scores_against_the_real_test_split` passed in the 1,694-test run |
| (5.17) | $\rho(t) = \Delta P_{\mathrm{p}}(t)/\Delta P_{\mathrm{r}}(t)$ | `backend/app/services/comparison.py` (`pressure_drop_ratio`); `simulation_stream.py` (`_build_comparison`) | PASS: per-sample spread of the ratio about 10⁻¹⁵ for patients A to E |
| (5.18) | $\rho = R_{\mathrm{total}}/R_{\mathrm{base}} = 1 + R_{\mathrm{extra}}/R_{\mathrm{base}}$ | as (5.17) | PASS for patients A (1.0266), B (1.1001), C (1.5515), D (4.8520), E-start (1.0594); each equals the code's ratio to 10⁻⁹ |
| (5.19) | $t(\tau) = t_{\mathrm{idx}}(\tau') + \lfloor(\tau-t_0)/L\rfloor L$ | `simulation_stream.py` (`stream_position`, `compute_loop_segment`) | PASS "(5.19) loop mapping ... (off-boundary)": 0 mismatches off sample boundaries; 24 cases where the folded time sits on a sample boundary differ by one 0.01 s step because of floating-point rounding, and the code's convention (last sample at or before the time) is kept; PASS "wire time strictly increases" |
| (5.20) | $f(x)$, linear and sigmoid, $k = 10$ | `backend/app/services/progression.py` (`schedule_fraction`) | PASS: largest difference from the formula 0.0 over 1,001 points |
| (5.21) | $e(t) = e_0 + (e_1 - e_0) f(t/T_p)$ | `progression.py` (`scheduled_effectiveness`) | PASS: largest error 0.0 |
| (5.22) | $e_{k+1} = \max\{e(t_{k+1}), e_k - \Delta_{\max}/s_{\mathrm{lesion}}, e_1\}$ | `progression.py` (`build_progression_plan`) | PASS: 152 steps; largest residual change 0.8783 pp (limit 1 pp); first residual 8 %, last 60 %; step effectiveness never below the schedule |
| (5.23) | $t^* = 3T/4$, $t_k = t^* + kT$ | `progression.py` (`flow_minimum_offset_s`) | PASS: switch at 0.600 s; switch times one beat apart |
| (5.24) | $r = (\rho_n - \rho_m)/(t_n - t_m)$ | `progression.py` (`compute_trend`) | PASS: rate 0.010000 against formula 0.010000 |
| (5.25) | $\tau_\theta = (\theta - \rho_n)/r$ | `progression.py` (`compute_trend`) | PASS: 115.000 s against formula 115.000 s |
| (5.26) | hysteresis, three-way rule | `progression.py` (`compute_trend`, `TREND_ENTER_RATE_PER_S`, `TREND_EXIT_RATE_PER_S`) | PASS for 11 rate-and-previous-state cases |

**Equation mismatches: none.** Every equation in Chapter 5 agrees with the code
it describes, to floating-point tolerance, on the checks above.

## Other numbers (Chapter 4)

| Value in text | Meaning | Original source |
|---|---|---|
| five layers | simulation, dataset, ML, backend, frontend | `docs/architecture.md` §1 |
| 10 router modules | modules in the API package, excluding the package initialiser | `backend/app/api/*.py` (ten files), counted 2026-10-13 |
| 39 routes; 37 HTTP; 2 WebSocket | route count | application's OpenAPI schema (32 HTTP operations) and the WebSocket route `/simulation/{session_id}/stream`, listed 2026-10-13 |
| nine tables | database tables | `backend/app/core/db.py` (`_SCHEMA`) |
| about 1,000 samples per channel | samples per run | `simulation/stentguard_sim/solver.py` (`n_steps = duration / timestep + 1` = 1,001); `docs/dataset_methodology.md` §5 |
| 25 Hz; 25 frames per second; 40 ms | stream rate | `backend/app/services/simulation_stream.py` (`BACKEND_EMIT_HZ = 25.0`) |
| 152 steps | progression plan for Patient E | `progression.py`, plan built in `check_ch5_equations.py` (152) and `switch_jump.py` (152) |
| seven demonstration patients | seeded patients | `scripts/seed_demo_patients.py` (`DEMO_PATIENTS`) |
| 1.0 s | measurement interval | `simulation_stream.py` (`MEASUREMENT_RECORD_INTERVAL_S = 1.0`) |
| 30 s | trend warning horizon | `simulation_stream.py` (`TREND_WARNING_S = 30.0`) |
| 10 s | trend window | `progression.py` (`TREND_WINDOW_S = 10.0`) |
| 2-beat window | feature window | `datasets/stentguard_datasets/windowing.py` (`DEFAULT_WINDOW_CYCLES = 2.0`) |
| 400 points | session trace bound | `frontend/src/hooks/useSessionTrace.ts` (`MAX_TRACE_POINTS = 400`) |
| 600 points | metrics history bound | `frontend/src/hooks/useMetricsHistory.ts` (`MAX_HISTORY_POINTS = 600`) |
| 4404; 4409 | WebSocket close codes | `simulation_stream.py` (`WS_CLOSE_SESSION_NOT_FOUND`, `WS_CLOSE_SESSION_ALREADY_STOPPED`) |
| 404; 422 | HTTP status codes | `backend/app/api/monitoring.py` (unknown identifiers return 404; configuration errors return 422) |
| 3 control messages | `pause`, `resume`, `stop` | `backend/app/schemas/simulation.py` (`StreamControlMessage`) |
| 17 features; 22 columns; 5 bookkeeping columns | feature schema | counted 2026-10-13: `MODEL_FEATURE_COLUMNS` (17); `datasets/stentguard_datasets/schema.py` `FEATURE_COLUMNS` (22) |
| StreamFrame fields and blocks (Table 4.4) | wire format | `backend/app/schemas/simulation.py` (`StreamFrame`, `ComparisonFrame`, `ProgressionFrame`, `TrendFrame`) |
| `measurements` velocity and geometry columns null | stream writes | `simulation_stream.py` (`_record_monitoring_snapshot`: `velocity_m_s=None, geometry=None`) |

## Other numbers (Chapter 5)

| Value in text | Meaning | Original source |
|---|---|---|
| 2.0 mm | baseline radius | `simulation/stentguard_sim/parameters.py` (`baseline_radius_mm`); `docs/mathematical_model.md` §6 |
| 40.0 mm | vessel length | `parameters.py` (`vessel_length_mm`) |
| 6.0 mm | lesion length | `parameters.py` (`stenosis_length_mm`) |
| 75 bpm | heart rate | `parameters.py` (`heart_rate_bpm`) |
| 2.0 mL/s | mean flow | `parameters.py` (`mean_flow_ml_s`) |
| 0.4 | waveform amplitude | `parameters.py` (`waveform_amplitude`) |
| 10.0 s; 0.01 s | duration; time step | `parameters.py` (`duration_s`, `timestep_s`) |
| 60.0 mmHg | reference pressure | `parameters.py` (`reference_pressure_mmhg`) |
| 3.5 × 10⁻³ Pa·s | blood viscosity | `parameters.py` (`blood_viscosity_pa_s`) |
| 0.85 | default stent effectiveness | `simulation/stentguard_sim/physics/stent.py` (`DEFAULT_STENT_EFFECTIVENESS`) |
| 2026-08-23 | calibration date of r₀ and Q̄ | `docs/mathematical_model.md` §10 |
| 0–9, 10–49, 50–69, 70–99 % | severity classes (Table 5.2) | `simulation/stentguard_sim/scenarios/presets.py` (`SEVERITY_CLASSES`); `docs/dataset_methodology.md` §3 |
| 9 % and 10 % | open gap in the classification | `presets.py` (`classify_severity` raises for values strictly between 9 and 10); `docs/dataset_methodology.md` §3 |
| 60–100 bpm; 1.5–2.5 mL/s; 0.3–0.5; 1.8–2.2 mm; 0.6–0.95 | sampling ranges (Table 5.3) | `datasets/stentguard_datasets/sampling.py` (`SamplingRanges`); `docs/dataset_methodology.md` §4 |
| 10.0 s; 0.01 s; 40 mm; 6 mm; 60 mmHg; 3.5 × 10⁻³ Pa·s | fixed parameters (Table 5.3) | `sampling.py` (`FIXED_*`); `docs/dataset_methodology.md` §4 |
| two cycles warm-up; two-cycle window; one-cycle step | windowing | `windowing.py` (`DEFAULT_WARMUP_CYCLES = 2`, `DEFAULT_WINDOW_CYCLES = 2.0`, `DEFAULT_STEP_CYCLES = 1.0`) |
| 1.6 s; 0.8 s | warm-up and step at 75 bpm | arithmetic: 2 × 0.8 s; 0.8 s |
| 1.6 s window | window length at 75 bpm | arithmetic: 2 × 0.8 s |
| nine windows | from one 10 s run at 75 bpm | `check_ch5_equations.py` (9 windows) |
| 1.2 s; 2.0 s | window length at the ends of the heart-rate range | arithmetic: 2 cycles at 100 bpm (0.6 s each) and at 60 bpm (1.0 s each) |
| 280 runs; 200 standalone; 40 pairs | medium dataset | `experiments/exp_0.1.0_medium_seed20260823/manifest.json` (`counts`); regenerated in memory on 2026-10-13 |
| 80 runs | runs in the 40 pairs | arithmetic: 40 × 2 |
| 240 cases | unique cases | manifest (`counts.unique_cases`); regenerated 2026-10-13 |
| 280,280 raw rows | raw rows | manifest (`counts.raw_rows`); regenerated 2026-10-13 |
| 1,001 rows per run | raw rows per run | `solver.py`; `docs/dataset_methodology.md` §5 |
| 2,758 feature rows | windowed rows | manifest (`counts.feature_rows`); regenerated 2026-10-13 |
| 69, 75, 66, 70 | runs per class (healthy, mild, moderate, severe) | manifest (`severity_distribution`); not re-derived in this run |
| 167, 37, 36 | case split (train, val, test) | manifest (`split_case_counts`); regenerated 2026-10-13 |
| 1,938, 433, 387 | feature rows per split | `experiments/exp_0.1.0_random_forest_v1/metrics.json` (`split_counts`) |
| 70 %, 15 %, 15 % | split fractions | `datasets/stentguard_datasets/splitting.py` (`DEFAULT_*_FRACTION`) |
| seed 20260823 | dataset seed | manifest (`seed`) |
| seven leakage columns | ground-truth columns kept out of features | `datasets/stentguard_datasets/schema.py` (`LEAKAGE_COLUMNS`), counted 2026-10-13 |
| 17 features in five groups (3, 3, 3, 4, 4) | Table 5.4 | `ml/stentguard_ml/features/loader.py`; counted 2026-10-13 |
| 300 trees | Random Forest | `ml/stentguard_ml/training/random_forest.py` (`N_ESTIMATORS = 300`) |
| 1,000 iterations | logistic regression limit | `ml/stentguard_ml/training/baseline.py` (`DEFAULT_MAX_ITER = 1000`) |
| 100 estimators; 0.1; depth 3 | gradient boosting | `ml/stentguard_ml/training/gradient_boosting.py` (`N_ESTIMATORS`, `LEARNING_RATE`, `MAX_DEPTH`) |
| random state 0 | all three candidates | `baseline.py`, `random_forest.py`, `gradient_boosting.py` (`RANDOM_STATE = 0`) |
| balanced class weights | Random Forest | `random_forest.py` (`CLASS_WEIGHT = "balanced"`) |
| four classes; three splits | $K$ in (5.12) and (5.13) | the four severity classes; the three splits |
| 1.08; 3.25 | status thresholds | `backend/app/services/comparison.py` (`WITHIN_HEALTHY_RANGE_MAX_RATIO`, `DEVIATING_MAX_RATIO`) |
| about 10.1 % | stenosis at which the formula ratio is 1.08 | `check_ch5_equations.py` (bisection on (5.2)–(5.5): 10.13 %) |
| 50 % | stenosis at which the formula ratio is 3.25 | `check_ch5_equations.py` (bisection: 50.00 %) |
| 1.0 | ratio without narrowing | (5.18) with $R_{\mathrm{extra}} = 0$; PASS |
| about 1.08; 3.25 | ratio at 10 % and at 50 % | `check_ch5_equations.py`: 1.0786 and 3.2500 |
| 0.47 mmHg | healthy peak pressure drop | `check_ch5_equations.py`: 0.468 mmHg |
| 2.27 mmHg | peak drop for Patient D's residual 56 % | `check_ch5_equations.py`: 2.271 mmHg |
| 1.8 mmHg; about 3 % | inlet-pressure difference at the peak; share of 60 mmHg | `check_ch5_equations.py`: 1.80 mmHg (unrounded 1.8026); 1.8 / 60 |
| about 5.2 times | velocity ratio for Patient D | `check_ch5_equations.py`: $(r_0/r_{\mathrm{eff}})^2 = 5.165$ |
| 19 % | lumen area of Patient D as a share of healthy | `check_ch5_equations.py`: 19.36 % |
| 1.03, 1.10, 1.55, 4.85, 1.06 | patient ratios A–E start | `check_ch5_equations.py`: 1.0266, 1.1001, 1.5515, 4.8520, 1.0594 |
| 56 % | Patient D residual | `scripts/seed_demo_patients.py` (stent effectiveness 0.30; lesion 80 %) |
| 0.90; 0.25; 120 s | Patient E stent schedule | `scripts/seed_demo_patients.py` (`progression_final_effectiveness = 0.25`, `progression_duration_s = 120.0`, `progression_shape = "sigmoid"`) |
| 80 %; 6 mm | Patient E lesion | `scripts/seed_demo_patients.py` (`LESION_SEVERITY_PCT`, `LESION_LENGTH_MM`) |
| 8 %; 60 % | residual narrowing at start and end | arithmetic: 80 × 0.10; 80 × 0.75 |
| 152 steps | progression plan | `check_ch5_equations.py` (152) |
| 0.88 percentage points | largest change in residual between steps | `check_ch5_equations.py`: 0.8783 pp |
| 1 percentage point | step limit | `progression.py` (`MAX_STEP_PP = 1.0`) |
| $k = 10$ | sigmoid steepness | `progression.py` (`SIGMOID_STEEPNESS = 10.0`) |
| 0.6 s; 0.75 T | first flow minimum | `check_ch5_equations.py` (0.600 s) and (5.23) |
| 0.041 mmHg; 0.276 mmHg | largest switch jump; largest in-beat jump, pressure drop | `docs/report/measurements/switch_jump.py` (addendum to the load record) |
| 0.019 m/s; 0.123 m/s | the same for velocity at the narrowing | `switch_jump.py` |
| about 15 % | ratio of switch jump to in-beat jump | `switch_jump.py`: 0.148 (pressure) and 0.152 (velocity) |
| 10 s; 0.8 s | trend window; minimum history | `progression.py` (`TREND_WINDOW_S`, `MIN_TREND_WINDOW_S`) |
| 0.001 and 0.0005 per s | hysteresis thresholds | `progression.py` (`STABLE_RATE_PER_S`, `TREND_EXIT_RATE_PER_S`) |
| 30 s | trend warning horizon | `simulation_stream.py` (`TREND_WARNING_S`) |
| 1.6 s; 10 cycles; 8.0 s; 9.6 s | loop segment | `check_ch5_equations.py` (`compute_loop_segment`: start 1.60 s, 10 cycles, length 8.00 s, end 9.60 s) |
| 130 to 220 ms | ML scoring time per window | `docs/api.md` (WebSocket section) and `docs/simulation_methodology.md` §5; **documented, not re-measured** for this report |
| 30 s | disconnect cleanup timer | `simulation_stream.py` (`DISCONNECT_TIMEOUT_S = 30.0`) |
| 25 Hz; 40 ms; 10 ms | frame rate, interval, sample spacing | `simulation_stream.py`; `docs/simulation_methodology.md` §5 |
| 120 s | demonstration duration | as Patient E |
| months | restenosis time course | [5], [6] (Section 2.1.3 of this report) |
| 7.8 × 10⁶ s; about 65,000 times | three months against 120 s | arithmetic: 90 days × 86,400 s = 7.776 × 10⁶ s; 7.776 × 10⁶ / 120 = 64,800 |

## Table values

| Table | Content | Source |
|---|---|---|
| 4.1 | main modules of each package | `docs/architecture.md` §3; the package directories |
| 4.2 | nine tables and their key columns | `backend/app/core/db.py` (`_SCHEMA`, migrations) |
| 4.3 | 39 routes | OpenAPI schema and WebSocket route, listed 2026-10-13 |
| 4.4 | StreamFrame fields | `backend/app/schemas/simulation.py`; `docs/api.md` (WebSocket section) |
| 5.1 | model parameters, defaults and provenance | `simulation/stentguard_sim/parameters.py`; `docs/mathematical_model.md` §6 |
| 5.2 | severity classes | `presets.py`; `docs/dataset_methodology.md` §3 |
| 5.3 | sampling ranges and fixed parameters | `sampling.py`; `docs/dataset_methodology.md` §4 |
| 5.4 | 17 features in five groups | `ml/stentguard_ml/features/loader.py`; `docs/ml_methodology.md` §3 |
| 5.5 | status thresholds and bands | `comparison.py`; `check_ch5_equations.py` |
| 5.6 | progression, trend and streaming constants | `progression.py`; `simulation_stream.py`; `windowing.py` |

## Figures

| Figure | File | Source |
|---|---|---|
| Fig. 4.1 | `docs/report/figures/stentguard-architecture.png` | copy of `docs/presentation_visuals/stentguard-architecture.svg` |
| Fig. 4.2 | `docs/report/figures/architecture_detailed.png` | `docs/report/figures/src/architecture_detailed.svg`; rendered from the source on 2026-10-13. Path and footer text was replaced with component names and a pointer to Appendix D |
| Fig. 4.3 | `docs/report/figures/data_flow_monitoring.png` | `docs/report/figures/src/data_flow_monitoring.svg`; rendered on 2026-10-13. Footer replaced |
| Fig. 4.4 | `docs/report/figures/fig_dark_patient_e_0120.png` (replaces the removed add-patient screenshot) | screenshot of the running dashboard, 2026-10-13 (`docs/report/figures_and_tables.md`) |
| Fig. 5.1 | `docs/report/figures/stentguard-methodology.png` | copy of `docs/presentation_visuals/stentguard-methodology.svg` |
| Fig. 5.2 | `docs/report/figures/stentguard-vessel-flow-closeup.png` | copy of `docs/presentation_visuals/stentguard-vessel-flow-closeup.svg` |

## Citations

| Cited as | Reference entry | Claim |
|---|---|---|
| [3] | Pijls et al. 1996 | FFR is a pressure ratio measured with a pressure wire at maximal hyperaemia; threshold 0.75 (Section 5.4) |
| [4] | Tonino et al. 2009 | FFR threshold 0.80 for stenting in the FAME design (Section 5.4) |
| [5], [6] | Dangas et al. 2010; Byrne et al. 2015 | restenosis develops over months after the procedure (Section 5.6) |
| [7] | Fung 1997 | textbook support for the Hagen–Poiseuille assumptions (Section 5.1) |
| [8] | Nichols et al. 2011 | textbook support for the order of magnitude of the vessel parameters (Table 5.1) |

## Items resolved in part 11d

| Item | Resolution |
|---|---|
| Baseline radius 2.0 mm (Table 5.1) | Now stated as an order-of-magnitude choice. [21] (Dodge et al. 1992; DOI 10.1161/01.cir.86.1.232, verified on Crossref) is cited for measured lumen diameters; the default is not taken from it. |
| Heart rate 75 bpm (Table 5.1) | Model default, not a quoted norm. Cited to [22] (Nanchen, Heart 104(13):1048–1049, 2018, DOI 10.1136/heartjnl-2017-312731, verified on Crossref; content not accessible, and a secondary summary reports 70/80 bpm thresholds) and [23] (Fox et al. 2007, J Am Coll Cardiol 50(9):823–830, DOI 10.1016/j.jacc.2007.04.079, verified on Crossref; rising risk above 60 bpm; tachycardia threshold 90 to 100 bpm). No peer-reviewed source checked gives a single adult resting range, so none is stated. |
| Blood viscosity 3.5 × 10⁻³ Pa·s (Table 5.1) | Stated as an order-of-magnitude choice. [24] (Ku 1997; DOI 10.1146/annurev.fluid.29.1.399, verified on Crossref) is cited for the context of arterial blood flow only. The 3–4 cP value is not confirmed by [23] in the abstract checked. |
| Run split 196 / 43 / 41 | Re-derived 2026-10-13 from the persisted dataset metadata (280 runs: train 196, val 43, test 41) and by an in-memory regeneration of the dataset with the same result. Confirmed; no correction needed. The committed experiment manifest records case counts only. |
| Access dates for [19] and [20] | Added: accessed Oct. 13, 2026. |

## Items still open

| Item | Status |
|---|---|
| ML scoring time (130 to 220 ms) | Documented in the API reference and the simulation methodology, not re-measured for this report. |
