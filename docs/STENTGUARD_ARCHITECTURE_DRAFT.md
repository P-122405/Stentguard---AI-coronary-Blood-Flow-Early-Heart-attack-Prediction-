# StentGuard Final Architecture

*Final architecture review · revision 2 · still design-only, nothing implemented*

The implementation-ready revision of the StentGuard architecture, incorporating all twenty approved decisions and the nine directed changes: classification-only MVP, a fully specified mathematical model, a reduced-order stent-effect abstraction, and an explicit experiment/reproducibility layer.

> **⚠ Non-clinical research prototype.** Every simulated value, prediction, and metric in this document and the resulting system is illustrative. StentGuard does not diagnose, does not replace a physician, and must never be presented as validated clinical guidance.

---

## Table of Contents

**Foundations**
1. [Executive summary](#1-executive-summary)
2. [Problem statement](#2-problem-statement)
3. [Project goals](#3-project-goals)
4. [Non-goals](#4-non-goals)
5. [Scientific and engineering assumptions](#5-scientific-and-engineering-assumptions)
6. [Medical / clinical disclaimer](#6-medical--clinical-disclaimer)
7. [Overall system architecture](#7-overall-system-architecture)
8. [Complete ASCII architecture diagram](#8-complete-ascii-architecture-diagram)
9. [End-to-end data flow](#9-end-to-end-data-flow)

**Simulation & math**
10. [Simulation architecture](#10-simulation-architecture)
11. [Mathematical model specification](#11-mathematical-model-specification)
12. [Scenario architecture](#12-scenario-architecture)
13. [Stent-effect modeling](#13-stent-effect-modeling)

**Data & ML**
14. [Synthetic dataset architecture](#14-synthetic-dataset-architecture)
15. [Dataset schema](#15-dataset-schema)
16. [Data preprocessing pipeline](#16-data-preprocessing-pipeline)
17. [ML architecture](#17-ml-architecture)
18. [ML feature design](#18-ml-feature-design)
19. [ML target/label design](#19-ml-targetlabel-design)
20. [ML training pipeline](#20-ml-training-pipeline)
21. [ML evaluation strategy](#21-ml-evaluation-strategy)
22. [Physics + ML interaction](#22-physics--ml-interaction)

**Real-time & services**
23. [Real-time simulation architecture](#23-real-time-simulation-architecture)
24. [WebSocket streaming architecture](#24-websocket-streaming-architecture)
25. [Backend architecture](#25-backend-architecture)
26. [API design](#26-api-design)
27. [Frontend architecture](#27-frontend-architecture)
28. [Visualization architecture](#28-visualization-architecture)
29. [Storage architecture](#29-storage-architecture)

**Reproducibility & structure**
30. [Experiment / reproducibility architecture](#30-experiment--reproducibility-architecture)
31. [Proposed repository structure](#31-proposed-repository-structure)
32. [Complete directory tree](#32-complete-directory-tree)
33. [Technology stack](#33-technology-stack)
34. [Dependency categories](#34-dependency-categories)

**Engineering practice**
35. [Testing architecture](#35-testing-architecture)
36. [Scientific validation strategy](#36-scientific-validation-strategy)
37. [Performance strategy](#37-performance-strategy)
38. [Security / privacy strategy](#38-security--privacy-strategy)
39. [Git / GitHub workflow](#39-git--github-workflow)
40. [Development environment](#40-development-environment)
41. [Documentation strategy](#41-documentation-strategy)

**Scope & roadmap**
42. [MVP definition](#42-mvp-definition)
43. [Core feature definition](#43-core-feature-definition)
44. [Advanced / future features](#44-advanced--future-features)
45. [Development phases](#45-development-phases)
46. [Phase dependencies](#46-phase-dependencies)
47. [Technical risks](#47-technical-risks)
48. [Risk mitigation](#48-risk-mitigation)

**Decisions**
49. [Key architectural decisions](#49-key-architectural-decisions)
50. [Decisions requiring future review](#50-decisions-requiring-future-review)

**Final output**
- [A. Final architecture summary](#a-final-architecture-summary)
- [B. What changed from the previous architecture](#b-what-changed-from-the-previous-architecture)
- [C. MVP — exactly what we will build first](#c-mvp--exactly-what-we-will-build-first)
- [D. What we are deliberately not building yet](#d-what-we-are-deliberately-not-building-yet)
- [E. Mathematical model that must be agreed before coding](#e-mathematical-model-that-must-be-agreed-before-coding)
- [F. Technologies that will be used](#f-technologies-that-will-be-used)
- [G. Technologies we are not using](#g-technologies-we-are-not-using)
- [H. Implementation order](#h-implementation-order)
- [I. Architectural risks](#i-architectural-risks)
- [J. Decisions requiring your approval](#j-decisions-requiring-your-approval)

---

## 1. Executive summary

StentGuard is finalized as five layers around one governing decision: **simulation first**. A 0D/network lumped-parameter hemodynamic simulator produces time-varying pressure and flow for configurable vessel/stenosis/stent scenarios; a synthetic dataset pipeline turns parameter sweeps into labeled tabular data; a baseline-first ML layer performs **flow-state / stenosis-severity classification** — and only that, for the MVP; a FastAPI backend exposes REST + WebSocket; a React/TypeScript dashboard renders it all in near-real-time on Canvas 2D.

Three things changed materially from the draft: the pressure-ratio task is removed from the MVP and renamed **Simulated Pressure Ratio** to permanently sever any implication of clinical FFR; the stent is now explicitly documented as a **reduced-order parameter-effect model**, not a mechanical stent simulation; and a new **experiments/** concept makes every simulation → dataset → model run independently reproducible for academic reporting.

This document is implementation-ready in the sense that Phase 1 (repository scaffolding) can begin the moment it is approved — but nothing has been built yet. Section 50 and the closing "Decisions Requiring User Approval" list what still needs a decision.

## 2. Problem statement

Coronary stenosis changes the pressure/flow relationship in ways central to interventional cardiology, but understanding that relationship — how narrowing degrades flow, how stenting restores it, how "intelligent monitoring" could assist interpretation — is hard to explore without invasive real measurements or lab equipment neither students nor most researchers have access to.

StentGuard's answer: a controllable, visual, physically-grounded simulation sandbox. A user configures a vessel and a stenosis, watches pressure/flow/velocity evolve under pulsatile inflow, compares stented vs. non-stented outcomes, and sees a model — trained purely on simulated scenarios — classify flow state from measurable-style signals. Every output is clearly labeled as simulation, never measurement.

## 3. Project goals

- Represent vessel geometry and the flow parameters that matter physically (radius, length, resistance, compliance, viscosity).
- Represent healthy, mild/moderate/severe stenosed, and stented states of the same vessel under one governing model.
- Simulate pulsatile, time-varying flow driven by a configurable heart rate.
- Generate reproducible synthetic datasets directly from simulation sweeps — no dependency on an external dataset existing.
- Train and serve an interpretable baseline classifier for flow-state / stenosis severity.
- Stream simulation state to a dashboard in near-real-time; visualize it intuitively.
- Let a user select, configure, and run scenarios interactively.
- Expose a clean, documented backend API decoupled from the simulator and the ML layer.
- Make every simulation → dataset → model run individually reproducible via an experiment record.

## 4. Non-goals

- **Not a medical device and not diagnostic** — no claim of clinical validity, regulatory clearance, or physician-replacement anywhere in the system.
- **No real patient data by default** — the system is fully functional on simulated data alone.
- **No full 3D CFD** in MVP or Core — see Section 10.
- **No pressure-ratio / FFR-style regression in the MVP** — deferred to Core, and never described as clinical FFR.
- **No physical stent mechanics** — no strut geometry, deployment mechanics, thrombosis, or endothelialization, at any scope level short of explicitly-flagged Future work.
- **No deep learning requirement** — baseline models are the MVP target; deep learning is optional Advanced-scope exploration, never a default.
- **No multi-user production system, no PostgreSQL, no cloud deployment, no GPU requirement** in MVP or Core.

## 5. Scientific and engineering assumptions

| Assumption | Impact if wrong |
|---|---|
| Development happens on a single CPU-only laptop/VM (Ubuntu, Python 3.12.3, Node 24.18.0, npm 11.16.0). | Every target in Section 37 is CPU-first; nothing assumes a GPU. |
| A single vessel with one stenosis segment is sufficient for MVP. | A branching coronary tree would require generalizing Sections 10–12 earlier than planned. |
| No specific public dataset is a hard requirement. | If one is required, Section 14's optional ingestion path moves up in priority. |
| Physiological constants (viscosity, density, loss coefficients) are literature-typical values for plausibility, never patient-specific. | Every such number is labeled "typical range (simulation)" in the UI and docs, never "normal value." |
| Stenosis-severity class thresholds (Section 19) are a synthetic labeling convention, not a diagnostic grading system. | Must never be presented as clinical grading in the UI/API/reports. |
| This is an academic/major-project deliverable — reproducibility and documented methodology are first-class, not optional polish. | Shapes Sections 30, 36, 41 as mandatory, not stretch, scope. |

## 6. Medical / clinical disclaimer

StentGuard is a research and educational software prototype. It is **not** a medical device, is not FDA/CE cleared or intended to be, and must never be used, presented, or marketed as a tool for diagnosing patients, guiding treatment, or replacing a qualified clinician's judgment. Specifically:

- All pressure, flow, and velocity values are outputs of a simplified, reduced-order simulation — not measurements of a real vessel or patient.
- Flow-state / stenosis-severity classes (Section 19) are **synthetic labels** assigned from simulation configuration, not a diagnostic grading scale, and are not derived from patient outcome data.
- The Core-scope **Simulated Pressure Ratio (SPR)** is a simulation-only quantity. It is structurally similar to, but explicitly distinct from, and never equated with, clinical fractional flow reserve (FFR), which is a measured quantity obtained in a real patient under pharmacologically-induced hyperemia.
- The stent representation is a reduced-order parameter-effect abstraction (Section 13) — it does not model any specific real device.
- No real patient data is used by default; if a public dataset is ever ingested it must be verified de-identified/licensed before use (Section 38).

This disclaimer is structural, not incidental — it must appear in the UI, in API responses that carry a prediction, and in every methodology document (Section 41).

## 7. Overall system architecture

Five layers, each independently testable and replaceable, plus a reproducibility layer that sits alongside all of them:

- **Simulation Engine** (Python, numpy/scipy) — owns the physics (Sections 10–13). No knowledge of HTTP, ML, or rendering.
- **Data & ML Layer** (Python, scikit-learn) — offline: sweeps the simulator into labeled data and trains the classifier. Online: loads the trained model and serves inference.
- **Backend / API Layer** (FastAPI) — orchestrates: scenario configs in, simulation driven, ML called, REST + WebSocket out. No domain logic of its own.
- **Real-time Transport** — WebSocket sessions carrying throttled simulation state; REST for everything else.
- **Frontend Dashboard** (React/TypeScript) — renders state, collects configuration, contains no physics or ML logic.
- **Experiment/Reproducibility Layer** (Section 30) — records what produced every dataset and model, cutting across all five layers without owning any of them.

## 8. Complete ASCII architecture diagram

```
┌──────────────────────────────────────────────────────────────────────────┐
│                              FRONTEND (React/TS)                          │
│  Scenario Selector · Controls · Live Vessel Canvas · Metrics · ML Panel   │
└───────────────▲──────────────────────────────────────────┬────────────────┘
                 │ REST (config, control, history)          │ WebSocket (live state)
                 │                                          │
┌────────────────┴──────────────────────────────────────────▼───────────────┐
│                          BACKEND — FastAPI                                │
│  routers: /scenarios /simulation /metrics /ml /datasets /health           │
│  session manager: one SimulationSession per active WS connection          │
└───────┬───────────────────────────────┬───────────────────┬───────────────┘
        │                               │                   │
        ▼                               ▼                   ▼
┌───────────────┐             ┌──────────────────┐   ┌───────────────────┐
│ SIMULATION     │             │ ML INFERENCE      │   │ STORAGE            │
│ ENGINE         │◄────────────┤ ENGINE            │   │ config/scenarios/  │
│ lumped-param   │  feature    │ loads trained      │   │ models/<ver>/      │
│ ODE network    │  window     │ classifier         │   │ data/synthetic/    │
│ + stenosis +   │             │ (scikit-learn)     │   │ logs/               │
│ stent-effect   │             │                    │   │                     │
└───────┬────────┘             └─────────▲──────────┘   └────────────────────┘
        │ batch/offline                  │ trained on
        ▼                                │
┌────────────────────────────────────────┴───────────────────────────────────┐
│               OFFLINE PIPELINE (scripts/, run manually or via CI)          │
│  parameter sweep → synthetic dataset → features → train → evaluate →       │
│  serialize model → write experiment record (experiments/exp_<id>/)         │
└──────────────────────────────────────────────────────────────────────────┘
```

## 9. End-to-end data flow

Two flows share the same simulation core but never run into each other at runtime.

### Offline: dataset → model

```
Scenario grid (config/scenarios/ + swept parameters)
        │
        ▼
Simulation engine runs each configuration to steady pulsatile state
        │
        ▼
Feature builder windows the trajectory → engineered features (Section 18)
        │
        ▼
Labeled rows appended to a versioned Parquet dataset (Section 15)
        │
        ▼
Grouped train/val/test split (by scenario/run, never by row)
        │
        ▼
Baseline models trained + compared (Section 20) → best serialized to models/<version>/
        │
        ▼
Experiment record written (Section 30): config, versions, metrics, seed, plots
```

### Online: live session

```
User starts a session (REST) → Simulation engine steps forward in real time
  → Backend throttles + packages state → WebSocket push to frontend
  → periodically, backend calls the loaded classifier on the latest
    feature window → prediction + confidence folded into the same push
```

The online path only ever *loads* a model artifact produced by the offline path — it never trains.

## 10. Simulation architecture

> **⚠ SUPERSEDED (Phase 2, 2026-08-23).** Sections 10–13 below describe the
> originally approved 3-node RC-network / pressure-ODE model. For this
> final-year academic project, that model has been **replaced** by a
> simpler, purely algebraic "physics-inspired reduced-order" model — no
> ODE, no compliance elements, no numerical solver. This section is kept
> for historical record only; it does not describe what is implemented.
> The current, authoritative specification is
> [`docs/mathematical_model.md`](mathematical_model.md).

Approach comparison (unchanged from the approved draft, restated for completeness):

| Approach | Scientific credibility | Compute cost | Explainability | Real-time fit | Training-data generation |
|---|---|---|---|---|---|
| Full 3D CFD | Highest | Minutes–hours per scenario; needs meshing | Low | Unusable | Unusable at required scale |
| 1D wave-propagation | High | Seconds per scenario | Medium | Feasible, nontrivial | Feasible, slower than 0D |
| **0D / network lumped-parameter (chosen)** | Good, well-established | Milliseconds per scenario | High | Excellent | Excellent |
| Pure resistive network (no compliance) | Low–medium | Trivial | High | Excellent | Excellent, less realistic |
| Hybrid physics + data-driven (PINN) | Potentially high, unproven here | High | Low–medium | Feasible post-training | Still needs the 0D model as ground truth |

**Confirmed decision: 0D/network lumped-parameter model** — a small chain of vessel segments (proximal → stenosis → distal), each a resistance/compliance element, integrated as one coupled ODE system. The full equation set is specified in Section 11.

## 11. Mathematical model specification

This is the specification that must be agreed before any simulation code is written. Every equation below states what it represents, why it is used, its assumptions, its inputs, its outputs, and its limitations.

### Equation 1 — Segment resistance (Hagen–Poiseuille)

```
R_i = 8 · η · L_i / (π · r_i⁴)
```

| | |
|---|---|
| **Represents** | Viscous resistance to flow through one cylindrical vessel segment. |
| **Why used** | Standard steady, low-Reynolds pipe-flow relation — the accepted starting point for lumped vascular resistance. |
| **Assumptions** | Newtonian fluid, laminar fully-developed flow, quasi-rigid cylindrical segment, no entrance effects. |
| **Inputs** | Viscosity η (fixed/config), segment length L_i (config), segment radius r_i (config; time-varying only for the stenosis/stent segment). |
| **Outputs** | R_i, in mmHg·s/mL (pressure-per-flow units). |
| **Limitations** | Breaks down at high Reynolds number / turbulence (handled separately, Equation 6); ignores pulsatile entrance (Womersley) effects. |

### Equation 2 — Compliance element (Windkessel)

```
C_i · dP_i/dt = Q_in,i − Q_out,i
```

| | |
|---|---|
| **Represents** | Elastic storage of blood volume in the arterial wall, buffering pulsatile inflow into a smoother pressure trace. |
| **Why used** | Without it the model shows unphysical pressure spikes following each inflow pulse; this is the standard reduced-order mechanism for the systolic-upstroke/diastolic-decay shape. |
| **Assumptions** | Linear (pressure-independent) compliance — real vessel stiffness is pressure-, age-, and disease-dependent; simplified here. |
| **Inputs** | Compliance C_i (config, literature-typical range), Q_in,i and Q_out,i (simulated). |
| **Outputs** | dP_i/dt, the pressure state derivative for segment i. |
| **Limitations** | Constant compliance is a known simplification; not fit to any specific patient population. |

### Equation 3 — Network governing system

```
state x = [P₁…Pₙ, Q₁…Qₙ]
dx/dt = f(x, t; θ),  θ = {R_i, C_i, geometry}
solved with scipy.integrate.solve_ivp
```

| | |
|---|---|
| **Represents** | Coupled evolution of pressure and flow across all chained segments, sharing boundary continuity like an electrical network. |
| **Why used** | Lets any number of segments (proximal → stenosis → distal, extendable later) be solved as one coherent system instead of segment-by-segment approximation. |
| **Assumptions** | Quasi-1D per segment (lumped, not spatially resolved within a segment), incompressible blood, isothermal. |
| **Inputs** | Segment resistances/compliances, inlet and outlet boundary conditions. |
| **Outputs** | Full P(t), Q(t) trajectory for every segment. |
| **Limitations** | No true spatial wave propagation within a segment (that is the 1D model, Future scope); segment count trades spatial resolution against compute cost. |

### Equation 4 — Pulsatile inlet condition

```
Q_in(t) = Q̄ · [1 + pulsatility_shape(t; heart_rate)]
```

| | |
|---|---|
| **Represents** | Time-varying inflow driven by heart rate, replacing a constant-inflow assumption. |
| **Why used** | Pulsatility is central to coronary flow behavior and drives the pulsatility-index ML feature (Section 18) and the animated visualization. |
| **Assumptions** | A parameterized, stylized systolic/diastolic waveform shape — a config-driven approximation, not a captured or patient-derived waveform. |
| **Inputs** | Mean flow Q̄ (config/derived), heart rate (user-controlled), waveform shape parameters (config). |
| **Outputs** | Time-varying Q_in(t) boundary condition. |
| **Limitations** | Illustrative shape only, not fit to real patient waveform data. |

### Equation 5 — Outlet boundary condition

```
P_out(t) = P_venous_ref   (or a simple terminal R/C load)
```

| | |
|---|---|
| **Represents** | How the modeled segment drains into the (unsimulated) rest of the circulation. |
| **Why used** | A lumped model needs a closing boundary condition; a fixed low reference (or a simple terminal resistance/compliance) approximates the downstream bed without simulating it. |
| **Assumptions** | The entire distal vascular bed is collapsed into one lumped terminal element — a large simplification of real microvascular complexity. |
| **Inputs** | Terminal resistance/compliance (config, literature-typical). |
| **Outputs** | The boundary relation that closes the ODE system. |
| **Limitations** | Does not capture distal autoregulation or myocardial-specific flow control — explicitly out of scope. |

### Equation 6 — Stenosis pressure loss (Young & Tsai form)

```
ΔP_stenosis = K_v·(η·Q)/r_s³  +  K_t·ρ·Q²·(1/r_s² − 1/r₀²)²
             viscous term            convective/turbulent term
```

| | |
|---|---|
| **Represents** | Extra pressure drop across a narrowed segment beyond plain Poiseuille resistance, from both added viscous loss and kinetic-energy loss as flow accelerates through and re-expands after the narrowing. |
| **Why used** | Poiseuille resistance alone systematically under-predicts pressure drop across a real stenosis, especially at higher severities; this correction is documented in stenosis-hemodynamics literature and is what gives the severe-stenosis scenario its distinct, credible behavior. |
| **Assumptions** | Idealized axisymmetric narrowing; loss coefficients K_v, K_t taken as literature-typical, not fit to this project's own data. |
| **Inputs** | Stenosis radius r_s (derived from severity_pct), reference radius r₀, flow Q (simulated), η, ρ (config). |
| **Outputs** | Additional ΔP folded into the stenosis segment's effective resistance. |
| **Limitations** | Coefficients are empirical/idealized; eccentric or irregular real plaque geometry is not modeled. |

### Equation 7 — Stent-effect parameter modification

```
r_stented = r₀ · stent_recovery_factor          (≤ 1, config, typically close to 1)
C_stented = C_healthy · stent_compliance_factor  (< 1 — stiffer than native wall)
```

| | |
|---|---|
| **Represents** | The net effect of stenting — restored luminal radius, altered local wall compliance — without modeling strut geometry. See Section 13 for the full disclaimer. |
| **Why used** | Gives the stented scenario a distinct, directionally-correct outcome (pressure/flow shift back toward the healthy case) using the same segment-parameter machinery as every other scenario, with no added mechanical simulation. |
| **Assumptions** | Explicit reduced-order abstraction — no strut geometry, deployment mechanics, thrombosis, or endothelialization. |
| **Inputs** | stent_recovery_factor, stent_compliance_factor (config, documented as illustrative, not device-specific). |
| **Outputs** | Modified r, C for the stented segment, feeding back into Equations 1–3. |
| **Limitations** | Cannot represent strut-level flow disturbance, in-stent restenosis, or any device-specific complication. |

### Equation 8 — Time-stepping / numerical integration

```
solve_ivp(f, t_span, x₀, method="Radau"/"BDF", rtol, atol)
```

| | |
|---|---|
| **Represents** | How the continuous ODE system (Equation 3) is advanced numerically. |
| **Why used** | Adaptive-step implicit solvers handle the stiffness that arises from combining fast pulsatile forcing with a wide range of segment resistances (a severe stenosis segment can be orders of magnitude more resistive than a healthy one). |
| **Assumptions** | Tolerance settings trade accuracy for speed; must pass the convergence check in Section 36. |
| **Inputs** | Initial state x₀, tolerances, method choice (config). |
| **Outputs** | x(t) trajectory at solver-chosen internal steps — decoupled from the backend emit rate (Section 23) by design. |
| **Limitations** | Adaptive internal step count varies by scenario; never assume it matches any external clock. |

### Equation 9 — Derived quantities

```
Wall shear stress:        τ ≈ 4·η·Q / (π · r³)
Instantaneous resistance: R(t) = ΔP(t) / Q(t)
Simulated Pressure Ratio: SPR = P_distal / P_proximal   (Core scope, Section 22)
```

| | |
|---|---|
| **Represents** | Quantities computed from simulated state for display, metrics, and ML features — never integrated directly. |
| **Why used** | Gives the dashboard and the classifier meaningful summary numbers beyond raw P/Q traces. |
| **Assumptions** | τ inherits the Poiseuille/laminar assumptions of Equation 1. |
| **Inputs** | Simulated P, Q, and r. |
| **Outputs** | τ, R(t), SPR. |
| **Limitations** | SPR is a simulation-only analog — see the glossary note below; must always carry that label, never "FFR." |

> **Simulated Pressure Ratio (SPR) ≠ clinical FFR.** FFR is measured invasively in a real patient under pharmacologically-induced hyperemia. SPR is a ratio of two simulated pressure values from a reduced-order model under a stylized inflow waveform. They are structurally analogous — both are distal/proximal pressure ratios — but SPR carries none of FFR's clinical validation, measurement protocol, or diagnostic meaning. Every UI label, API field, and document referencing this quantity must use "Simulated Pressure Ratio" or "SPR (simulation-only)," never "FFR" unqualified.

### Parameter taxonomy

| Parameter | Category | Example / source |
|---|---|---|
| Blood viscosity η, density ρ, stenosis loss coefficients K_v/K_t, typical coronary radius/length ranges | literature-derived | Cited hemodynamics-literature typical ranges — documented in docs/mathematical_model.md, never claimed patient-specific |
| Heart rate, stenosis severity/location/length, stent factors, waveform shape, solver tolerances, node count | configurable assumption | Set per scenario or engine config — user- or developer-controlled |
| Severity-class thresholds (Section 19) | synthetic | Chosen for label separation in the classification task, not a diagnostic scale |
| Experimentally calibrated parameters | calibrated | None in MVP — no real experimental data available yet; this category exists in the taxonomy for honesty and is revisited only if/when real data is ingested (Future scope) |

## 12. Scenario architecture

Unchanged in mechanism from the draft: a scenario is declarative data, never code.

```yaml
scenario:
  id: severe-stenosis-stented
  label: "Severe stenosis, post-stent"
  vessel: { radius_mm: 3.0, length_mm: 40 }
  stenosis: { severity_pct: 80, location_frac: 0.5, length_mm: 6 }
  stent: { present: true, segment: stenosis,
           recovery_factor: 0.95, compliance_factor: 0.6 }
  heart_rate_bpm: 75
  duration_s: 10
  tags: [stenosis, stented, severe]
```

A **scenario registry** loads and validates every file under `config/scenarios/` against a pydantic schema at startup — a malformed scenario fails fast and visibly. New scenarios are always new YAML files; the engine never changes to add one. The MVP scenario set (Section 42) — healthy, mild, moderate, severe, stented — are five instances of this one schema.

## 13. Stent-effect modeling

**StentGuard does not simulate a physical stent.** There is no strut mesh, no deployment mechanics, no thrombosis or endothelialization model, and no patient- or device-specific stent sizing anywhere in this architecture, at any scope level short of explicitly-flagged Future work.

What is modeled is a **reduced-order stent-effect abstraction**: the stenosed segment's effective radius is restored toward nominal, and its wall compliance is reduced (stiffer than native tissue), via the two config factors in Equation 7 (Section 11). This is the same segment-parameter machinery used for every other scenario — stenting is not a special code path, it is a different parameter set flowing through the identical equations.

This gives the "stented" scenario a directionally correct, explainable outcome — pressure and flow shift back toward the healthy case — which is exactly what the classifier and the dashboard need to demonstrate the concept. It is explicitly insufficient for anything requiring device-level fidelity, and the architecture makes no attempt to be.

## 14. Synthetic dataset architecture

The system is fully functional with **zero external datasets** — synthetic, simulation-generated data is the primary and, for MVP, only source.

**Generator:** a parameterized scenario sweep (`scripts/generate_dataset.py`) iterates vessel/stenosis/heart-rate/stent combinations across the MVP category ranges (Section 19), runs each through the simulation engine, windows the resulting trajectory (Section 16), and appends labeled rows to a versioned Parquet file with an accompanying JSON manifest (generation config hash, sim engine version, row count, class balance, random seed).

Public datasets remain an **optional Core/Future enrichment** (approved decision 4) — never a dependency of the MVP pipeline, and gated on verifying license/de-identification before ingestion (Section 38).

## 15. Dataset schema

| Column | Type | Role | Scope |
|---|---|---|---|
| run_id, scenario_id | string | Identity / grouping key for splitting | MVP |
| window_start_s, window_end_s | float | Time window this row summarizes | MVP |
| p_mean, p_std, p_pulsatility_index (proximal & distal) | float | Feature | MVP |
| q_mean, q_std, q_pulsatility_index (proximal & distal) | float | Feature | MVP |
| vessel_radius_mm, stenosis_severity_pct, heart_rate_bpm, stent_present | float / bool | Feature (known configuration) | MVP |
| flow_state_class | enum | Label — classification target | MVP |
| pressure_ratio_sim (SPR, distal/proximal) | float | Label — regression target | Core |
| dataset_version, generated_at, sim_engine_version, seed | string | Metadata / reproducibility, links to experiments/ | MVP |

Splitting is grouped by `scenario_id`/`run_id`, never by row. Leakage prevention: the exact configured `stenosis_severity_pct` is retained as metadata for auditing but excluded from the classifier's feature set — only signals a plausible external observer could measure feed the model.

## 16. Data preprocessing pipeline

```
Raw simulation trajectory (P(t), Q(t) per node)
        │
        ▼
Discard warm-up transient (first N cycles, until pulsatile steady state)
        │
        ▼
Slide a fixed-width window (e.g. 2–3 cardiac cycles) across the remaining trace
        │
        ▼
Per window: compute mean/std/pulsatility-index per signal → one feature row
        │
        ▼
Attach known configuration columns + label (Section 19)
        │
        ▼
Append to versioned Parquet dataset; scalers fit on train split only, saved with the model
```

Missing data does not occur in synthetic generation (simulation output is complete by construction); an imputation policy is only defined, separately and explicitly, if/when a public dataset is ever ingested — it is never silently applied to synthetic rows.

## 17. ML architecture

**MVP: one task only — flow-state / stenosis-severity classification.** The pressure-ratio regression task is Core scope (Section 43), never MVP, per Change 2.

### Task A — Flow-state classification (MVP)

Input: windowed pressure/flow features (Section 18) plus known configuration. Target: `healthy / mild / moderate / severe` (Section 19). Baseline models evaluated in order: **Logistic Regression** (interpretable floor) → **Random Forest** → **Gradient Boosting**. No deep learning in MVP — a small tabular feature set is exactly the regime where tree ensembles are the established strong baseline and remain far more explainable.

### Task B — Simulated Pressure Ratio regression (Core, not MVP)

Input: proximal-side signal only (distal withheld at inference). Target: SPR (Section 11, Equation 9). Deferred to Core so the MVP stays focused on one well-validated task; when built, it is reported against a naive physics-only baseline and always labeled per the glossary note in Section 11.

## 18. ML feature design

| Feature group | Fields | Rationale |
|---|---|---|
| Pressure statistics | p_mean, p_std, p_pulsatility_index (proximal, distal) | Captures both the level and the pulsatile shape of the pressure signal |
| Flow statistics | q_mean, q_std, q_pulsatility_index (proximal, distal) | Same, for flow — resistance changes show up here as much as in pressure |
| Known configuration | vessel_radius_mm, heart_rate_bpm, stent_present | Legitimately known at inference time (it's how the scenario was set up) — not the quantity being predicted |

`stenosis_severity_pct` is deliberately excluded from the feature set for Task A — including it would let the classifier trivially look up its own label.

## 19. ML target/label design

Flow-state classes are defined directly from the configured `stenosis_severity_pct` (percent luminal diameter reduction) using a fixed, documented threshold table:

| Class | Stenosis severity (config) | Note |
|---|---|---|
| Healthy | 0–9% | Includes minor baseline vessel irregularity for label diversity |
| Mild | 10–49% | — |
| Moderate | 50–69% | — |
| Severe | ≥ 70% | — |

These cut points are loosely informed by commonly published angiographic severity conventions (the same order-of-magnitude breakpoints — roughly <50% / 50–69% / ≥70% — appear widely in cardiology literature as rough visual categories), **adapted here purely as a synthetic labeling convention for a classification task.** They are not a diagnostic threshold, are not derived from patient outcome data, and are fully configurable. This is flagged explicitly in Section 50 as a value the user should confirm or adjust before dataset generation.

## 20. ML training pipeline

```
scripts/train_baseline.py
  → load dataset (Section 15), verify manifest hash
  → grouped train/val/test split by scenario_id
  → fit scaler on train only
  → train Logistic Regression, Random Forest, Gradient Boosting
  → evaluate all three on val split (Section 21)
  → select best by macro-F1; refit on train+val
  → final test-split evaluation (reported, not used for selection)
  → serialize model.joblib + manifest.json → models/<version>/
  → write experiment record → experiments/exp_<id>/ (Section 30)
```

## 21. ML evaluation strategy

| Aspect | Approach |
|---|---|
| Validation strategy | Grouped k-fold by scenario_id (never row-level) |
| Primary metric | Macro-F1 (guards against class imbalance across the four severity classes) |
| Supporting metrics | Confusion matrix, per-class precision/recall, calibration curve |
| Confidence | Calibrated `predict_proba`, surfaced in the UI as a confidence value alongside the predicted class — never presented as a diagnostic probability |
| Explainability | Feature importances by default; SHAP as an optional Core addition |
| Baseline comparison | All three candidate models reported side by side — the report must show the winner actually beat the simpler baselines, not assume it |
| Inference latency target | < 50 ms per prediction on CPU |

## 22. Physics + ML interaction

> **Confirmed: Simulation → ML.** The simulator generates labeled ground truth; ML trains on that data and infers against a partial, realistic-looking signal at runtime.

Rejected alternatives, restated: ML-only has no grounding and no way to generate labels; simulation-only never demonstrates "intelligent monitoring"; ML→simulation doesn't map to a need here; a full physics-informed hybrid (PINN) is unproven within this timeline and is Future scope, not rejected outright.

**Guardrail against a trivial model, restated for the MVP task:** the classifier never receives `stenosis_severity_pct` as a feature (Section 18) — it must infer severity from signal shape, the same partial-observability constraint that will apply to the Core-scope SPR regression task.

## 23. Real-time simulation architecture

Four clocks, kept explicitly distinct so the frontend never receives every internal solver step:

```
Simulation timestep (internal, adaptive, ~1–5 ms sim-time per solver step)
        │  Section 11, Eq. 8 — accuracy-driven, independent of everything below
        ▼
Backend streaming/update frequency (~20–30 Hz, wall-clock)
        │  throttles how often a packaged state is pushed, regardless of
        │  how many internal solver steps occurred in between
        ▼
Frontend rendering frequency (~60 fps, requestAnimationFrame)
        │  interpolates smoothly between backend updates — never blocked
        │  waiting on the solver
        ▼
ML inference frequency (~1 Hz, or every N backend updates)
        │  predictions don't need per-frame precision; decoupled to keep
        │  inference off the animation hot path
```

This decoupling is the direct answer to Change 5: the backend, not the solver or the frontend, owns the emit rate, and the frontend never sees a raw per-solver-step feed.

## 24. WebSocket streaming architecture

**WebSocket for the live stream, REST for everything else** (approved decisions 8–9). Rejected: polling (too high-latency for animation, wasteful), SSE-only (one-directional — the same channel needs to carry pause/resume/live-parameter control without opening a second connection type).

```
Session lifecycle:
  POST /simulation/start  → backend creates a SimulationSession,
                             spawns a background asyncio task, returns ws_url
  WS   connect             → client subscribes to that session's stream
  WS   message (server→client, throttled to backend emit rate):
       { "t": 3.482,
         "pressure": { "proximal": 118.2, "distal": 96.4 },
         "flow":     { "proximal": 4.1,  "distal": 3.6 },
         "geometry": { "nodes": [...] },
         "ml_prediction": { "flow_state": "moderate", "confidence": 0.82 } }
  WS   message (client→server, optional control):
       { "action": "pause" | "resume" | "stop" }
  POST /simulation/{id}/stop → ends the session, closes the socket
```

**Backpressure:** if a client can't keep up, the backend drops intermediate states rather than queuing — the client always sees the most recent state, never a growing backlog. **Session cleanup:** a session with no connected client for a configurable timeout is stopped automatically to avoid orphaned background tasks.

## 25. Backend architecture

**FastAPI** (approved decision 6) — chosen over Flask (no native async/WebSocket ergonomics without extensions) and Django (ORM/admin/templating overhead this project doesn't need). Async fits the one-session-per-WebSocket model naturally; Pydantic validation doubles as living documentation; the auto-generated OpenAPI spec is a direct asset for the academic write-up.

Module layout: `api/` (routers), `core/` (settings), `schemas/` (Pydantic models), `services/` (thin glue to the simulation and ML packages, imported as libraries — never reimplemented in the backend).

## 26. API design

| Method & path | Purpose |
|---|---|
| GET /health | Liveness/readiness |
| GET /scenarios | List available scenario configs |
| GET /scenarios/{id} | Fetch one scenario's full config |
| POST /simulation/start | Begin a session, returns session_id + ws_url |
| POST /simulation/{id}/stop | End a session |
| WS /simulation/{id}/stream | Live state push + control (Section 24) |
| GET /metrics/{session_id} | Derived metrics summary for a session |
| POST /ml/predict | Run inference against a feature window (also used internally by the streaming loop) |
| GET /ml/models | List available model versions + evaluation summaries |
| GET /datasets | Dataset metadata (version, size, class balance) |

## 27. Frontend architecture

**React + TypeScript + Vite** (approved decision 7) — chosen over Next.js (unneeded SSR/routing machinery), Vue, and Svelte (smaller ecosystem fit for this charting/canvas-heavy UI). TypeScript matters specifically because the WebSocket payload (Section 24) has real structure worth typing end-to-end.

Server state (scenario list, model info) via a cached fetch layer; streaming state via a dedicated WebSocket hook feeding a small local store. MVP panels: scenario selector, simulation controls, animated vessel visualization, pressure/flow/velocity metrics, time-series charts, ML prediction panel (Section 42).

## 28. Visualization architecture

**Canvas 2D** (approved decision 10) — the vessel is a tapered tube in cross-section, not a 3D scene; a hand-rolled 2D renderer is simpler and has large performance headroom for a laptop target.

| Quantity | Visual encoding |
|---|---|
| Vessel geometry / stenosis | Wall outline from the radius profile — visibly narrows at the stenosis segment |
| Velocity | Particle speed and density along the centerline |
| Pressure | Color gradient along the vessel wall |
| Stent (reduced-order) | Overlay mesh graphic on the stented segment — visual cue only, not a geometric simulation |
| Flow/pressure over time | Live-appending line charts, proximal vs. distal traces |

## 29. Storage architecture

**No relational database in MVP** (approved decisions 13–14). Filesystem storage for everything; SQLite is available in Core scope, not required until persistence across restarts is actually needed.

| Data | Storage | Format |
|---|---|---|
| Scenario definitions | Filesystem, version-controlled | YAML |
| Synthetic datasets | Filesystem (gitignored), regenerable from manifest | Parquet + JSON manifest |
| Trained models | Filesystem (gitignored), top-level `models/` | joblib + JSON manifest |
| Experiment records | Filesystem, `experiments/` (Section 30) | JSON + small plot files |
| Run/session history | Core scope: SQLite (single file, zero server) | — |
| Logs | Filesystem, rotating | Plain text / JSON lines |

## 30. Experiment / reproducibility architecture

New in this revision (Change 6). Every simulation sweep and every model training run produces one **experiment record** — enough to explain and, in principle, regenerate the result, without duplicating heavy data.

```
experiments/
└── exp_2026-08-30_severity-clf-v1/
    ├── manifest.json     # experiment_id, created_at, description,
    │                     # scenario_config_ref (path + content hash),
    │                     # parameter_ranges, random_seed,
    │                     # sim_engine_version, dataset_version,
    │                     # feature_version, model_version,
    │                     # software_versions (python/numpy/scipy/sklearn)
    ├── metrics.json      # evaluation metrics summary
    └── plots/            # small PNG/SVG summary plots only
```

**Explicitly does not contain:** the full dataset (referenced by `dataset_version`, which points into `data/synthetic/`) or the full model binary (referenced by `model_version`, which points into `models/`). The record is a pointer-plus-summary, not a duplicate archive — kept small enough to reasonably version-control for the academic report even if the raw data and model artifacts stay gitignored.

## 31. Proposed repository structure

| Directory | Owns | Must not contain |
|---|---|---|
| simulation/ | Physics only (Sections 10–13) | API routes, model training code |
| ml/ | Feature engineering, training, inference code | HTTP handling, UI code, trained artifacts (those live in models/) |
| models/ | Serialized trained-model artifacts + manifests | Code — this is an artifact store, not a package |
| backend/ | Orchestration, session management, API contracts | Physics equations, model-fitting logic (import, don't reimplement) |
| frontend/ | Presentation and user input only | Any physics or ML computation |
| data/ | Generated/ingested datasets and their manifests | Code, trained models |
| experiments/ | Reproducibility records (Section 30) | Full datasets, full model binaries |
| config/ | Declarative scenario definitions | Logic — scenarios are data, not scripts |

## 32. Complete directory tree

```
StentGuard/
├── README.md
├── .gitignore
├── .env.example
├── pyproject.toml
├── docker-compose.yml            # Core scope
├── docs/
│   ├── architecture.md           # this document, formalized
│   ├── mathematical_model.md     # Section 11, with literature citations
│   ├── simulation_methodology.md
│   ├── dataset_methodology.md
│   ├── ml_methodology.md
│   ├── api.md
│   └── limitations.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/                  # routers: scenarios, simulation, ml, metrics, health
│   │   ├── core/                 # settings, config loading
│   │   ├── schemas/               # pydantic request/response models
│   │   └── services/             # glue to simulation + ml packages
│   └── tests/
├── simulation/
│   └── stentguard_sim/
│       ├── physics/                # network ODE, stenosis term, stent-effect term
│       ├── scenarios/               # loader + validator
│       ├── solver.py
│       └── validation/             # analytical/conservation/convergence checks
├── ml/
│   └── stentguard_ml/
│       ├── features/
│       ├── training/
│       ├── inference/
│       └── evaluation/
├── models/                          # trained-model artifacts (gitignored)
│   └── <model_version>/{model.joblib, manifest.json}
├── data/
│   ├── synthetic/                   # gitignored, regenerable, Parquet
│   ├── raw/                         # gitignored, optional public data (Core/Future)
│   └── schemas/                     # dataset schema docs / JSON schema
├── experiments/                      # reproducibility records (Section 30)
│   └── exp_<id>/{manifest.json, metrics.json, plots/}
├── frontend/
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── hooks/                   # websocket hook, api hooks
│       ├── viz/                     # canvas renderer, charts
│       └── api/                     # typed client
├── config/
│   └── scenarios/*.yaml
├── scripts/                          # sweep, train, evaluate, run-experiment CLIs
└── tests/                            # cross-cutting integration/e2e
```

## 33. Technology stack

| Layer | Choice |
|---|---|
| Simulation | Python, numpy, scipy (solve_ivp) |
| ML | scikit-learn, joblib; XGBoost only if it earns its place over Gradient Boosting |
| Backend | FastAPI, uvicorn, Pydantic, native WebSockets |
| Frontend | React, TypeScript, Vite, Recharts (or comparable), Zustand for streaming state |
| Storage | Filesystem (YAML/Parquet/joblib) + SQLite in Core scope |
| Testing | pytest, httpx, hypothesis; Vitest + React Testing Library; Playwright (Advanced) |
| Tooling | ruff/black, mypy, ESLint/Prettier, pre-commit |

## 34. Dependency categories

Nothing below is installed yet.

| Group | Packages | Why |
|---|---|---|
| Simulation | numpy, scipy | ODE integration, numerical arrays |
| ML | scikit-learn, joblib, pandas | Baseline classifier, serialization, tabular handling |
| Backend | fastapi, uvicorn, pydantic-settings, websockets | API layer, config, streaming |
| Frontend | react, typescript, vite, recharts, zustand | Dashboard, charts, streaming state |
| Testing | pytest, pytest-asyncio, httpx, hypothesis, vitest, @testing-library/react | Unit/API/property/component tests |
| Dev | ruff, black, mypy, eslint, prettier, pre-commit | Lint/format/type-check gate before commit |

## 35. Testing architecture

| Level | Tooling | Checks |
|---|---|---|
| Unit | pytest | Resistance calc, stenosis loss term, stent-effect term, feature builder |
| Simulation validation | pytest + hypothesis | Analytical-limit match, conservation, monotonicity, convergence (Section 36) |
| Data pipeline | pytest | Schema conformance, no scenario-level leakage |
| ML | pytest | Metric floors, prediction shape/range, monotonicity sanity (predicted severity should track true severity) |
| Backend API | pytest + httpx TestClient | Contract tests, WebSocket message shape |
| Frontend | Vitest + Testing Library | Component rendering, hook behavior |
| Integration | pytest | Full scenario run through the real API, not mocks |
| End-to-end | Playwright (Advanced scope) | Dashboard driven as a real user would |

## 36. Scientific validation strategy

Software tests confirm the code does what it was written to do; this confirms the numbers mean something.

1. **Analytical limiting cases** — zero stenosis, zero compliance must reduce the network solution to the closed-form Poiseuille result within numerical tolerance.
2. **No-stenosis behavior** — the healthy scenario should show minimal proximal/distal pressure drop, consistent with plain resistance.
3. **Increasing-stenosis behavior** — pressure drop and derived SPR (Core) must move monotonically and directionally correctly as severity increases from mild to severe.
4. **Flow/pressure consistency** — Q and ΔP must remain related through the segment's effective resistance at every timestep, within tolerance.
5. **Conservation behavior** — flow continuity across chained segments holds at every timestep (no mass appearing or vanishing at a segment boundary).
6. **Time-step sensitivity** — halving the solver step size must not materially change the result.
7. **Numerical stability** — the solver must not diverge or oscillate unboundedly across the full MVP scenario range, including the stiffest (severe stenosis) case.
8. **Parameter sensitivity** — spot-check that varying viscosity, heart rate, and vessel radius each move the output in the expected direction and rough magnitude.
9. **Physiological plausibility within the stated simplified model** — steady-state outputs fall within literature-typical order-of-magnitude ranges, logged as a sanity check only.
10. **Comparison with literature/reference ranges** — where appropriate, resistance and pressure-drop outputs are compared against published order-of-magnitude figures for coronary hemodynamics, cited in `docs/mathematical_model.md`.

None of the above constitutes or implies clinical validation — it establishes that the simulation is internally consistent and physically plausible at the level of a reduced-order model.

## 37. Performance strategy

| Budget | Target |
|---|---|
| Simulation step compute | Sub-millisecond per step for the MVP single-vessel network |
| ML inference latency | < 50 ms per prediction, CPU only |
| Backend emit rate | ~20–30 Hz, independent of solver step rate |
| Frontend frame rate | 30–60 fps on Canvas 2D |
| Memory | Rolling, bounded history buffer — no unbounded growth in a long-running session |
| Dataset scale (MVP) | Thousands–low tens of thousands of rows from the parameter sweep, CPU/laptop-friendly |

CPU-first throughout (approved decision 15); no GPU requirement anywhere in MVP or Core.

## 38. Security / privacy strategy

- No real patient data by default; any future public dataset must be verified de-identified/licensed before ingestion.
- Secrets live in `.env` (gitignored), never in code or committed config.
- CORS restricted to the known frontend origin.
- All API inputs validated at the boundary via Pydantic.
- Dependency scanning (`pip-audit`, `npm audit`) recommended in the dev workflow.
- Structured logs contain no PII/patient-like fields by construction.
- Every UI surface and API response carrying a prediction includes the non-diagnostic disclaimer (Section 6).

## 39. Git / GitHub workflow

- **Branches:** one per component/phase — `feature/simulation-core`, `feature/backend-api`, `feature/ml-baseline`, `feature/frontend-dashboard`, etc.
- **Commits:** Conventional-style prefixes (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`).
- **Before commit:** relevant test suite green.
- **Tags:** at milestones — `v0.1-mvp`, `v0.2-core`.
- **Experiment tracking:** the lightweight `experiments/` manifest (Section 30) is sufficient at this scale — no MLflow/W&B for MVP.

## 40. Development environment

| Item | Value |
|---|---|
| OS | Ubuntu Linux |
| Python | 3.12.3, existing venv at `/home/avinash/projects/StentGuard/.venv` (gitignored) |
| Node.js / npm | 24.18.0 / 11.16.0 |
| Editor | VS Code |
| VCS / hosting | Git, GitHub — single repository (approved decision 19) |
| Command compatibility | All commands bash/Linux-compatible — no Windows/PowerShell assumptions (approved decision 20) |

## 41. Documentation strategy

| Document | Purpose |
|---|---|
| README.md | Quickstart — what this is, how to run it |
| docs/architecture.md | This document, formalized as the living reference |
| docs/mathematical_model.md | Section 11 in full, with literature citations for every literature-derived parameter |
| docs/simulation_methodology.md | Implementation notes, documented simplifications |
| docs/dataset_methodology.md | Schema, generation process, splitting/leakage policy |
| docs/ml_methodology.md | Task definition, model choices, evaluation results |
| docs/api.md | Endpoint reference, complementing FastAPI's auto-generated OpenAPI docs |
| docs/limitations.md | Non-clinical boundary, known simplifications, future work — restates Section 6 |

## 42. MVP definition

**Simulation:** one vessel/network configuration; healthy, mild stenosis, moderate stenosis, severe stenosis, and stented scenarios; pulsatile flow; pressure, flow rate, velocity; basic derived metrics.

**Data:** synthetic simulation-generated dataset; parameterized scenario generator; grouped train/val/test split; leakage prevention.

**ML:** flow-state / stenosis-severity classification only; baseline models (logistic regression, random forest, gradient boosting); evaluation metrics; inference endpoint.

**Backend:** FastAPI; REST; WebSocket; simulation control; simulation state; metrics; ML inference.

**Frontend:** scenario selector; simulation controls; animated vessel visualization; moving flow particles; pressure/flow/velocity metrics; time-series charts; ML prediction panel.

**Testing:** unit tests; simulation sanity tests; conservation checks; monotonicity checks; timestep/convergence checks; ML tests; backend tests.

No pressure-ratio regression, no SQLite, no Docker, no scenario comparison UI, no deep learning — all explicitly deferred (Sections 43–44).

## 43. Core feature definition

Added once MVP is demonstrable:

- Scenario comparison (side-by-side)
- Richer vessel configurations, larger parameter sweeps
- Improved dataset generation
- Experiment management tooling built on the Section 30 record format
- SQLite, if persistence becomes useful
- Model comparison reporting
- Simulated Pressure Ratio regression (Task B, Section 17) — always labeled per the Section 11 glossary
- Data export functionality
- Improved visualization
- Docker / local-deployment packaging

## 44. Advanced / future features

Explicitly does not block the MVP:

- Temporal ML models, deep learning — explored only if they measurably earn their place over the baselines
- Uncertainty estimation beyond calibrated probabilities
- More complex / branching vessel networks
- Improved hemodynamic models (1D wave-propagation, full 3D CFD)
- Richer 2D/3D visualization
- Public/real dataset integration
- Advanced model explainability (SHAP dashboards)
- Cloud deployment
- Physics-informed ML (PINNs)

## 45. Development phases

| Phase | Deliverable |
|---|---|
| 0 | Architecture + mathematical specification (this document) |
| 1 | Repository / project scaffolding |
| 2 | Simulation core |
| 3 | Simulation validation (Section 36) |
| 4 | Scenario generator |
| 5 | Synthetic dataset pipeline |
| 6 | ML baseline models |
| 7 | Backend API |
| 8 | Real-time WebSocket simulation |
| 9 | Frontend dashboard |
| 10 | Frontend + backend + simulation integration |
| 11 | End-to-end testing |
| 12 | Experiments and evaluation |
| 13 | Documentation and final demonstration |

The proposed sequence is adopted as given — it is architecturally sound (physics validated before anything depends on it; ML trained before the backend needs a model to load; streaming built only once there's a session to stream). See Section 46 for the one legitimate parallelization opportunity.

## 46. Phase dependencies

| Phase | Hard dependency | Note |
|---|---|---|
| 2 — Simulation core | Phase 0 (equations agreed) | Cannot start meaningfully before Section 11 is approved |
| 3 — Simulation validation | Phase 2 | Written test-first against Section 36 where practical |
| 4 — Scenario generator | Phase 3 | Needs a validated engine to generate against, not just a running one |
| 5 — Dataset pipeline | Phase 4 | — |
| 6 — ML baseline | Phase 5 | — |
| 7 — Backend API | Phases 2, 6 | Needs the engine and a model to wrap; does not need the WebSocket layer yet |
| 8 — WebSocket streaming | Phase 7 | Builds on the session concept established by REST control endpoints |
| 9 — Frontend dashboard | Phase 7 (API contract) | **Parallelization note:** static, non-live panels (scenario selector, configuration forms) can be built against the Phase 7 API contract concurrently with Phase 8, rather than strictly waiting for it — only the live-canvas/WebSocket panel needs Phase 8 finished |
| 10 — Integration | Phases 8, 9 | — |
| 11 — E2E testing | Phase 10 | — |
| 12 — Experiments/evaluation | Phase 6 onward (can run continuously) | Not a single blocking phase — experiment records accumulate from Phase 5 onward; Phase 12 is the consolidation/reporting pass |
| 13 — Documentation | All above | Drafted incrementally alongside each phase, finalized last |

## 47. Technical risks

- Scientific credibility — a lumped model may read as "too simple" for blood flow.
- ML triviality — a classifier could shortcut to features that implicitly encode the label.
- Real-time performance — WebSocket + canvas animation could stutter under load.
- Scope creep — the brief spans a large surface area across five layers plus reproducibility.
- Severity-threshold defensibility — the synthetic class boundaries (Section 19) could be challenged as arbitrary if not clearly framed.
- SPR/FFR confusion — any inconsistent labeling in UI copy risks implying clinical meaning that doesn't exist.
- Timeline pressure for a solo/small student team.

## 48. Risk mitigation

| Risk | Mitigation |
|---|---|
| Scientific credibility | Every equation grounded in named literature (Section 11); Section 36's validation suite is a visible, reportable artifact |
| ML triviality | `stenosis_severity_pct` excluded from the feature set (Section 18); monotonicity sanity test (Section 35) checks the model tracks severity through signal shape, not a shortcut |
| Real-time performance | Backend emit rate decoupled from solver step rate and render rate (Section 23); small WebSocket payloads; backpressure drops stale state (Section 24) |
| Scope creep | Strict MVP/Core/Advanced gating (Sections 42–44); MVP is classification-only, one scenario family, no regression task |
| Threshold defensibility | Thresholds explicitly labeled synthetic and configurable (Section 19); flagged in Section 50 for confirmation before dataset generation |
| SPR/FFR confusion | Single glossary definition (Section 11) referenced everywhere the quantity appears; disclaimer is structural, not a one-time note (Section 6) |
| Timeline pressure | Phased plan with an achievable, demoable MVP as the first checkpoint (Section 45) |

## 49. Key architectural decisions

| Decision | Status |
|---|---|
| 0D/network lumped-parameter simulation | Approved |
| Simulation-first, synthetic-data-primary architecture | Approved |
| Public datasets as optional later enrichment only | Approved |
| FastAPI backend / React+TS+Vite frontend | Approved |
| REST for control, WebSocket for streaming | Approved |
| Canvas 2D visualization | Approved |
| Filesystem storage for MVP; Parquet for datasets; SQLite optional Core; no PostgreSQL | Approved |
| CPU-first; deep learning not required for MVP | Approved |
| Scientific validation and reproducibility mandatory | Approved |
| Single repository; Linux/bash-compatible commands | Approved |
| MVP ML task narrowed to flow-state/severity classification only (Change 1) | Approved this revision |
| Pressure-ratio task renamed "Simulated Pressure Ratio," moved to Core (Change 2) | Approved this revision |
| Stent modeled as reduced-order parameter effect, not mechanics (Change 3) | Approved this revision |
| Full equation-level mathematical specification required pre-code (Change 4) | Approved this revision |
| Four-clock real-time decoupling (sim/backend/frontend/ML) (Change 5) | Approved this revision |
| experiments/ reproducibility layer introduced (Change 6) | Approved this revision |
| MVP scope narrowed per Change 7 | Approved this revision |

## 50. Decisions requiring future review

Distinct from Section 49 — these are not yet locked and should be revisited before or during the phases noted.

- **Exact severity-class thresholds** (10% / 50% / 70%, Section 19) — confirm or adjust before Phase 5 (dataset generation).
- **Outlet boundary condition detail** — fixed reference pressure vs. a simple terminal Windkessel element (Section 11, Eq. 5) — confirm before Phase 2.
- **Segment/node count for MVP** — a minimal 3-segment chain (proximal/stenosis/distal) vs. a finer discretization for visualization smoothness — confirm before Phase 2.
- **Literature citations** for viscosity, density, and stenosis loss coefficients — need to be gathered and pinned in `docs/mathematical_model.md` before Phase 13, ideally before Phase 2.
- **Whether experiment manifests are committed to git** or left fully gitignored alongside the data/models they reference — confirm before Phase 5.
- **Dataset scale target** for the MVP sweep grid (exact row count) — confirm before Phase 5.
- **Heart-rate waveform shape detail** — simple two-phase approximation vs. a more detailed stylized shape — confirm before Phase 2.
- **Hard deadline / academic milestone dates** that should reorder phase priorities — not yet provided.

---

## A. Final architecture summary

Five decoupled layers — simulation, data/ML, backend, real-time transport, frontend — plus a cross-cutting experiment/reproducibility layer. A 0D lumped-parameter hemodynamic model (Section 11) drives everything downstream: it generates the synthetic dataset, trains a baseline flow-state classifier, and streams live state to a Canvas 2D dashboard over WebSocket at a throttled, backend-owned rate. Nothing here requires a GPU, a database server, or deep learning.

## B. What changed from the previous architecture

- MVP ML narrowed to one task — flow-state/severity classification — with explicit, documented thresholds.
- Pressure-ratio regression pulled out of MVP, renamed Simulated Pressure Ratio (SPR), permanently distinguished from clinical FFR.
- Stent modeling reframed explicitly as a reduced-order parameter-effect abstraction, not mechanics.
- A full equation-by-equation mathematical specification added (Section 11) — this did not exist at this level of detail before.
- Real-time architecture now names four distinct clocks explicitly, with the frontend never receiving raw solver steps.
- A new experiments/ reproducibility layer, absent from the draft.
- MVP scope re-scoped and tightened per Change 7 — smaller and more precisely bounded than the draft's MVP.

## C. MVP — exactly what we will build first

One vessel/network with healthy, mild, moderate, severe, and stented scenarios under pulsatile flow; a synthetic dataset generator with leakage-safe splitting; a baseline classifier (logistic regression → random forest → gradient boosting) for flow-state/severity; a FastAPI backend (REST + WebSocket); a React dashboard with scenario selection, live animated vessel visualization, metrics, time-series charts, and an ML prediction panel; and the full testing/validation suite from Sections 35–36. Full detail in Section 42.

## D. What we are deliberately not building yet

Pressure-ratio/SPR regression, SQLite, Docker, scenario comparison UI, public dataset ingestion, deep learning, uncertainty quantification beyond calibrated probabilities, branching vessel networks, 1D wave-propagation or 3D CFD, 3D visualization, cloud deployment, and physics-informed ML. All deferred to Core or Advanced/Future (Sections 43–44) and none block the MVP.

## E. Mathematical model that must be agreed before coding

The nine equations in Section 11: segment resistance (Hagen–Poiseuille), Windkessel compliance, the coupled network ODE system, the pulsatile inlet condition, the outlet boundary condition, the stenosis pressure-loss term (Young & Tsai form), the stent-effect parameter modification, the time-stepping scheme, and the derived quantities including the SPR definition and its glossary distinction from clinical FFR.

## F. Technologies that will be used

Python 3.12, numpy, scipy, scikit-learn, joblib, pandas, FastAPI, uvicorn, Pydantic, native WebSockets, React, TypeScript, Vite, a lightweight charting library, Zustand, pytest/hypothesis/httpx, Vitest/React Testing Library, filesystem storage with YAML/Parquet/joblib, ruff/black/mypy/ESLint/Prettier.

## G. Technologies we are not using

Full 3D CFD solvers, 1D wave-propagation solvers (deferred), deep learning frameworks (deferred, not required), PostgreSQL, Docker (deferred to Core), Next.js/Vue/Svelte, WebGL/Three.js, MLflow/W&B, GPU-dependent tooling, and any cloud deployment platform.

## H. Implementation order

Phase 0 (this document) → 1 (scaffolding) → 2 (simulation core) → 3 (simulation validation) → 4 (scenario generator) → 5 (dataset pipeline) → 6 (ML baseline) → 7 (backend API) → 8 (WebSocket streaming) → 9 (frontend dashboard, static panels may start once Phase 7's contract exists) → 10 (integration) → 11 (E2E testing) → 12 (experiments/evaluation, running continuously from Phase 5) → 13 (documentation, drafted incrementally, finalized last). Full dependency detail in Sections 45–46.

## I. Architectural risks

Scientific credibility of the reduced-order model; ML shortcutting to a leaked feature; real-time animation performance; scope creep across five layers; defensibility of synthetic severity thresholds; SPR/FFR labeling confusion; solo/small-team timeline pressure. Full list and mitigations in Sections 47–48.

## J. Decisions requiring your approval

1. **Severity thresholds** — Confirm the 10% / 50% / 70% synthetic class boundaries (Section 19), or specify different cut points.
2. **Outlet boundary condition** — Fixed reference pressure, or a simple terminal Windkessel element (Section 11, Eq. 5)?
3. **Segment/node count** — Minimal 3-segment chain, or a finer discretization for visualization smoothness?
4. **Dataset scale** — Confirm a target row count for the MVP parameter-sweep dataset.
5. **Experiment manifests in git** — Committed to version control, or left gitignored alongside the data/models they reference?
6. **Heart-rate waveform detail** — Simple two-phase approximation, or a more detailed stylized systolic/diastolic shape?
7. **Timeline** — Any hard deadline or academic milestone date that should reorder the phase priorities in Section 45?
8. **Proceed to Phase 1** — With the above resolved (or accepted as proposed), approve starting repository/project scaffolding — still no application code, per this document's scope.

---

*StentGuard — final architecture review, revision 2. No files created, modified, or committed during this phase. Awaiting approval before Phase 1 begins.*
