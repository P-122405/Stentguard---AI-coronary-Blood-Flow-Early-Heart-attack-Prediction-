# Source checklist — Chapters 1 to 3

Every number, citation, figure and table in `ch01_introduction.md`,
`ch02_literature_survey.md` and `ch03_system_requirements.md`, with its
source. Numbers were extracted mechanically from the chapter text (code
spans and headings excluded) and each was matched to a file. Section
numbers such as "2.1" and document section references such as "§4" are not
listed.

Status: every item below has a source. No `[TODO]` remains in the three
chapters.

## Chapter 1 — Introduction (1,705 words)

### Numbers

| Value in text | Meaning | Source |
|---|---|---|
| about 2 ms | one simulator call | `PROJECT_CONTEXT.md` §4 |
| 280 | simulation runs in the training dataset | `experiments/exp_0.1.0_medium_seed20260823/manifest.json` (`counts.total_runs`) |
| 1,694 | passing backend/simulation/ML tests | `README.md` "Testing"; `PROJECT_CONTEXT.md` §8 (full run 2026-10-13) |
| 395 | passing frontend tests | `README.md` "Testing"; `PROJECT_CONTEXT.md` §8 |
| 2.0 mm, 40 mm, 6 mm | default vessel radius, vessel length, lesion length | `docs/mathematical_model.md` §6 |
| 0–9 %, 10–49 %, 50–69 %, 70–99 % | synthetic severity classes | `docs/dataset_methodology.md` §3 |

### Citations

| Cited as | Reference entry (`docs/report/references.md`) | Claim it supports |
|---|---|---|
| [1] | Gould, Lipscomb, Hamilton 1974 | coronary flow reserve as maximal over resting flow (checked, verification log) |
| [3] | Pijls et al. 1996 | FFR as a pressure-wire index at maximal hyperaemia |
| [4] | Tonino et al. 2009 (FAME) | FFR-guided PCI improved outcomes over angiography |
| [5] | Dangas et al. 2010 | in-stent restenosis in the DES era; re-narrowing after the procedure |
| [6] | Byrne, Joner, Kastrati 2015 | ISR and stent thrombosis the two main causes of stent failure (abstract checked) |
| [10] | Shi, Lawford, Hose 2011 | lumped (0D) models represent a segment by lumped elements |
| [13] | Morris et al. 2016 | CFD needs meshing, boundary conditions, computing time |
| [14] | Taylor, Fonte, Min 2013 | CT-based FFR by CFD is a specialised pipeline |
| [15] | Itu et al. 2016 | ML trained on synthetic data used to approximate CFD-based FFR |

### Figures and tables

| Item | File |
|---|---|
| Fig. 1.1 | `docs/report/figures/stentguard-coronary-flow-illustration.png` (copy of `docs/presentation_visuals/…svg`) |
| Fig. 1.2 | `docs/report/figures/stentguard-vessel-scenarios.png` |

### Other facts

| Fact | Source |
|---|---|
| Disclaimer wording and permanent display | `frontend/src/components/DisclaimerBanner.tsx`; `README.md` |
| Disclaimer attached to every prediction response | `README.md` "Current capabilities"; `PROJECT_CONTEXT.md` §10 |
| Non-goals | `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §4; `docs/mathematical_model.md` §5 |
| Objectives 1–6 and their locations | `README.md` "What's implemented"; module paths listed in each objective |
| Single split, test evaluated once | `PROJECT_CONTEXT.md` §9 |
| In-memory sessions lost on restart | `PROJECT_CONTEXT.md` §9; `docs/limitations.md` |

## Chapter 2 — Literature Survey (2,973 words)

### Numbers

| Value in text | Meaning | Source |
|---|---|---|
| 0.75 | FFR threshold proposed by Pijls et al. | [3] (checked, verification log) |
| 0.80 | FFR threshold for stenting in FAME | [4] (checked) |
| 1.08, 3.25 | StentGuard status thresholds | `backend/app/services/comparison.py` lines 62–63 |
| 60 mmHg | fixed reference pressure | `docs/mathematical_model.md` §6; `docs/demo_script.md` Q13 |
| 0.47 mmHg, 2.27 mmHg, 1.8 mmHg, about 3 % | healthy and failing-stent peak pressure drops; inlet difference | `docs/demo_script.md` Q13 |
| 56 % | Patient D residual narrowing | `docs/demo_script.md` Q13, Part 3 |
| two minutes | Patient E progression duration (120 s) | `scripts/seed_demo_patients.py` |
| about 2 ms | one simulator call | `PROJECT_CONTEXT.md` §4 |
| 17 | model features | `docs/ml_methodology.md` §3 |
| two-heartbeat window | feature window length | `docs/dataset_methodology.md` §6 |
| 300 | trees in the Random Forest | `docs/ml_methodology.md` §5 |
| 0.860, 0.854, 0.573 | validation macro-F1 of RF, GB, LogReg | `docs/ml_methodology.md` §6 |
| 0.9225, 0.9242, 387 | test accuracy, macro-F1, test windows | `docs/ml_methodology.md` §6 |
| 30 | misclassified test windows (all healthy/mild) | `docs/ml_methodology.md` §6 |
| 10 % | healthy/mild boundary | `docs/dataset_methodology.md` §3 |
| 12 % | Patient B residual narrowing, classed healthy | `docs/demo_script.md` Q6 |
| 25 Hz | stream rate | `docs/simulation_methodology.md` §5; `simulation_stream.py` `BACKEND_EMIT_HZ` |

### Citations

| Cited as | Reference entry | Claim it supports |
|---|---|---|
| [1] | Gould et al. 1974 | coronary flow reserve concept |
| [2] | Young and Tsai 1973 (I) | stenosis pressure drop: viscous term plus a flow-squared expansion term |
| [3] | Pijls et al. 1996 | FFR definition; 0.75 threshold vs non-invasive ischaemia tests |
| [4] | Tonino et al. 2009 | FAME design (≤ 0.80) and one-year composite outcome |
| [5] | Dangas et al. 2010 | review of ISR in the DES era |
| [6] | Byrne et al. 2015 | two main causes of stent failure; falling incidence |
| [7] | Fung 1997 | Hagen–Poiseuille resistance and its assumptions |
| [8] | Nichols, O'Rourke, Vlachopoulos 2011 | departures of arterial flow from those assumptions |
| [9] | Sutera and Skalak 1993 | history of Poiseuille's law |
| [10] | Shi et al. 2011 | 0D and 1D models; lumped elements; wave propagation in 1D |
| [11] | Westerhof et al. 2009 | Windkessel and its element forms |
| [12] | Formaggia et al. 2009 | multiscale framework and model coupling |
| [13] | Morris et al. 2016 | CFD outputs, workflow and need for validation |
| [14] | Taylor et al. 2013 | FFR from CT angiography by CFD |
| [15] | Itu et al. 2016 | ML trained on synthetic anatomies with a reduced-order model; compared with invasive FFR in a patient cohort (checked via secondary sources; no figures quoted) |
| [16] | Breiman 2001 | Random Forest construction; convergence; internal error and importance estimates |
| [17] | Pedregosa et al. 2011 | scikit-learn implementations |
| [18] | Brier 1950 | Brier score definition |

### Figures and tables

| Item | Source |
|---|---|
| Table 2.1 | composed in the chapter from [3], [4], [14], [15], `docs/simulation_methodology.md` §5, `docs/api.md`, `docs/limitations.md`; listed in `docs/report/figures_and_tables.md` |

### Other facts

| Fact | Source |
|---|---|
| Stent as residual = pre × (1 − effectiveness) | `simulation/stentguard_sim/physics/stent.py`; `docs/mathematical_model.md` §3 |
| R_base, R_extra, Q(t), ΔP, v | `docs/mathematical_model.md` §3 |
| Model assumptions | `docs/mathematical_model.md` §4 |
| Draft proposed Windkessel and Young–Tsai terms | `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §11, Eq. 2 and Eq. 6 |
| As-built supersedes draft | `docs/architecture.md` §16 A |
| Not CFD; "real-time" is replay; not clinical monitoring | `docs/architecture.md` §18 |
| Rendered vessel carries values only at its ends | `docs/architecture.md` §17 |
| Calibration in-sample; confidence is a vote share | `docs/ml_methodology.md` §7 |
| Leakage control; split by case | `docs/dataset_methodology.md` §8, §10 |

## Chapter 3 — System Requirements (1,471 words, including tables)

### Numbers

| Value in text | Meaning | Source |
|---|---|---|
| i5-1235U, 10 cores, 12 threads, 7.7 GB, build 10.0.26200 | development machine | `docs/report/measurements/load_2026-10-13.md` (read from the OS) |
| about 2 ms | one simulator call | `PROJECT_CONTEXT.md` §4 |
| 0.128 s | Patient E start route | `docs/report/measurements/load_2026-10-13.md` |
| 152 | progression steps | `docs/api.md` "Simulated progression" |
| about 0.15 s | plan build alone | `docs/api.md` |
| 30 s, 743 frames, 24.7 frames/s, 25 Hz | stream measurement and target | `docs/report/measurements/load_2026-10-13.md`; `simulation_stream.py` |
| 3.3 s, about 11 % | CPU time while streaming | `docs/report/measurements/load_2026-10-13.md` |
| 248 MB | peak working set | `docs/report/measurements/load_2026-10-13.md` |
| 478 MB, 94 MB, 34 MB, about 606 MB | disk footprint | `docs/report/measurements/load_2026-10-13.md` |
| 64-bit dual-core, 4 GB, 1 GB | minimum requirement | **estimate**, labelled as such in the text, derived from the rows above |
| required versions (≥ 3.11, ≥ 0.110, …) | Table 3.1 "Required" | `pyproject.toml`; `frontend/package.json`; `README.md` (Node/npm) |
| used versions (3.11.9, 0.141.1, …) | Table 3.1 "Used" | `requirements-lock.txt`; `docs/report/measurements/load_2026-10-13.md` (Node 24.11.1, npm 11.6.2) |
| 33 | registered routes | 33 route decorators in `backend/app/api/*.py`; `PROJECT_CONTEXT.md` §5 |
| 1 percentage point; about 16 % | progression step limit; switch jump vs in-beat jump | `progression.py` `MAX_STEP_PP`; `docs/demo_script.md` Q15 |
| 0.001, 0.0005 per s | trend hysteresis | `backend/app/services/progression.py` |
| Python 3.11.9 and 3.12.3 | identical metrics | `docs/ml_methodology.md` §9; `README.md` |
| once per simulated second | measurement throttle | `simulation_stream.py` `MEASUREMENT_RECORD_INTERVAL_S` |
| 400 | trace bound | `frontend/src/hooks/useSessionTrace.ts` `MAX_TRACE_POINTS` |
| 1,694; 395 | test counts | `README.md`; `PROJECT_CONTEXT.md` §8 |

### Citations

| Cited as | Reference entry | Claim it supports |
|---|---|---|
| [17] | Pedregosa et al. 2011 | scikit-learn used for the classifier |
| [19] | FastAPI (web) | backend framework |
| [20] | React (web) | frontend library |

### Figures and tables

| Item | Source |
|---|---|
| Table 3.1 | `pyproject.toml`, `frontend/package.json`, `requirements-lock.txt`, `README.md`, measurements note |
| Table 3.2 | routes in `backend/app/api/*.py` and `docs/api.md`; components in `frontend/src/components/`, `frontend/src/hooks/`; checked: events are displayed by `core/EventTimeline.tsx`, measurements and predictions have client wrappers only (`api/coreClient.ts`) |
| Table 3.3 | sources in each row |

## Fixes made during this check

- Ch. 2: a clause stating why the healthy/mild boundary is hard to separate had no source and was removed.
- Ch. 2: the description of [5] was narrowed to the scope its title supports.
- Ch. 3: FR8 originally mapped the history routes to summary cards; the code shows only events are displayed, so the mapping was corrected.
- Ch. 3: a sentence implied the plan build (0.15 s) was part of a shorter start time (0.128 s); the two are now stated as separate runs.
- Ch. 3: the disk-space line was a `[TODO]`; it was measured and filled.
