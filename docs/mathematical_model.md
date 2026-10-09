# StentGuard Mathematical Model — Phase 2 (Physics-Inspired Reduced-Order Simulation)

> **Not a medical device.** StentGuard is an academic/research software prototype.
> It does not diagnose, does not measure a real patient, and must never be
> presented as clinically validated. Every value below is the output of a
> deliberately simplified, illustrative simulation.

## 1. Why this supersedes the earlier model

The architecture draft (`docs/STENTGUARD_ARCHITECTURE_DRAFT.md`, Sections 10–13)
originally specified a 3-node RC-network / pressure-ODE model integrated with
`scipy.integrate.solve_ivp`. For this final-year academic project, that model
is **superseded** by a simpler, purely **algebraic** (no ODE, no compliance,
no numerical solver) physics-inspired model. It keeps the same qualitative
pipeline — stenosis severity → effective radius → resistance → pressure drop →
flow/velocity — while being easier to implement, validate, and explain.

## 2. Units

Internal physics (`simulation/stentguard_sim/physics/`) uses **SI**
exclusively: metres, pascals, cubic-metres/second, seconds, pascal-seconds.
Scenario configuration and simulation output use clinical/display units
(mm, mmHg, mL/s, bpm). Exactly four conversion functions exist
(`simulation/stentguard_sim/units.py`) and are the *only* place any unit
conversion happens:

| Function | Conversion |
|---|---|
| `mm_to_m` / `m_to_mm` | 1 mm = 10⁻³ m |
| `mmhg_to_pa` / `pa_to_mmhg` | 1 mmHg = 133.322 Pa |
| `ml_per_s_to_m3_per_s` / `m3_per_s_to_ml_per_s` | 1 mL = 10⁻⁶ m³ |
| `bpm_to_period_s` | T = 60 / HR |

## 3. Governing equations

All equations are algebraic (no differential equations, no ODE state).

**Geometry:**
```
A(r) = π r²
r_eff = r0 · (1 − stenosis_percentage / 100)          [0 ≤ stenosis_percentage < 100]
```

**Resistance** (Hagen–Poiseuille-inspired, one formula family reused twice —
not two independently-sourced formulas bolted together):
```
R_base  = 8·η·L      / (π · r0⁴)              -- whole vessel at healthy radius
R_extra = 8·η·L_sten / π · (1/r_eff⁴ − 1/r0⁴)   -- ADDITIONAL loss from narrowing
R_total = R_base + R_extra
```
`R_extra` is *exactly* zero when `r_eff = r0` (i.e. `stenosis_percentage = 0`)
— the healthy-vessel limiting case is exact by construction, not
approximately small. `R_extra` is strictly increasing as `r_eff` decreases.

**Pressure–flow** (flow is the driven/primary quantity; pressure is derived from it, never generated independently):
```
Q(t)        = Q_mean · (1 + A·sin(2π t / T)),   T = 60 / heart_rate_bpm
ΔP_base(t)  = Q(t) · R_base
ΔP_extra(t) = Q(t) · R_extra
ΔP_total(t) = ΔP_base(t) + ΔP_extra(t)
P_inlet(t)  = P_ref + ΔP_total(t)                (P_ref = fixed reference/outlet pressure)
```

**Velocity** (derived, not independently generated):
```
v_baseline(t) = Q(t) / A(r0)
v_stenosis(t) = Q(t) / A(r_eff)
```

**Reduced-order stent effect** — a parameter substitution, not a separate
model or mechanical simulation:
```
residual_stenosis_percentage = pre_stent_stenosis_percentage · (1 − stent_effectiveness)
```
`simulate_after_stent(...)` computes this residual percentage and then calls
the *exact same* simulator used everywhere else — stenting is a different
input, never a different code path.

## 4. Assumptions and simplifications

- Newtonian, incompressible fluid; laminar, fully-developed flow (Hagen–Poiseuille assumptions).
- Rigid vessel geometry for the duration of one simulation run (no compliance, no fluid–structure interaction).
- One lumped vessel, no branching, no spatial discretization within a segment.
- The stenosis is one lumped narrowed region of configurable length, not a spatially resolved throat/entrance/exit geometry.
- The pulsatile waveform is a single-harmonic sinusoid — a deliberate simplification, not fit to any captured or patient-derived waveform.
- The downstream circulation is collapsed into one fixed reference pressure (no Windkessel, no autoregulation).
- Unidirectional forward flow only; `0 ≤ waveform_amplitude < 1` guarantees `Q(t) > 0` everywhere, so reverse flow is never reached.
- `stenosis_percentage = 100` (complete occlusion) is out of scope for this reduced-order model (division by `r_eff⁴ → ∞`) and is rejected by input validation.

## 5. Limitations

- Not CFD: no spatial velocity/pressure field, no mesh, no Navier–Stokes, no turbulence model.
- Not a mechanical stent simulation: no strut geometry, deployment mechanics, tissue interaction, thrombosis, or endothelialization.
- Not patient-specific: no real anatomy, no fitted/calibrated parameters.
- Not clinically validated: passing the tests in Section 7 establishes internal, qualitative consistency only — never diagnostic accuracy.
- Absolute magnitudes (e.g. peak velocity at severe stenosis) are illustrative order-of-magnitude outputs of the chosen default parameters, not claims about real coronary hemodynamics. The defaults were calibrated (§10) only so these magnitudes look plausible for an academic demonstration — this is still not a clinical validation.

## 6. Parameter provenance

Every default in `ScenarioParams` (`simulation/stentguard_sim/parameters.py`) is tagged with one of:

| Tag | Meaning |
|---|---|
| **LITERATURE-INSPIRED** | Order-of-magnitude value drawn from commonly cited hemodynamics literature; not fit to any dataset; exact citation **TO BE SOURCED**. |
| **MODEL ASSUMPTION** | Chosen for numerical/behavioral convenience (e.g. keeping flow positive), not derived from any source. |
| **SYNTHETIC EXPERIMENT** | Illustrative value for demonstrating the pipeline; arbitrary beyond "physically plausible order of magnitude". |

| Parameter | Default | Tag |
|---|---|---|
| `baseline_radius_mm` | 2.0 mm | LITERATURE-INSPIRED (typical epicardial coronary order of magnitude; TO BE SOURCED) — calibrated 2026-08-23, see §10 |
| `vessel_length_mm` | 40.0 mm | SYNTHETIC EXPERIMENT |
| `stenosis_length_mm` | 6.0 mm | SYNTHETIC EXPERIMENT |
| `heart_rate_bpm` | 75 bpm | LITERATURE-INSPIRED (typical resting adult heart rate) |
| `mean_flow_ml_s` | 2.0 mL/s | SYNTHETIC EXPERIMENT — calibrated 2026-08-23, see §10 |
| `waveform_amplitude` | 0.4 | MODEL ASSUMPTION |
| `duration_s` | 10.0 s | SYNTHETIC EXPERIMENT |
| `timestep_s` | 0.01 s | MODEL ASSUMPTION |
| `reference_pressure_mmhg` | 60.0 mmHg | MODEL ASSUMPTION |
| `blood_viscosity_pa_s` | 3.5×10⁻³ Pa·s | LITERATURE-INSPIRED (typical whole-blood viscosity ≈ 3–4 cP; TO BE SOURCED) |
| `stent_effectiveness` | 0.85 | MODEL ASSUMPTION (reproduces the illustrative 75%→~11% example only) |

None of these values should be presented, in the UI, API, or any report, as a clinical measurement or a validated physiological constant.

## 7. Synthetic severity classes (not diagnostic thresholds)

| Class | `stenosis_percentage` | Representative value used by `simulate_scenario(...)` |
|---|---|---|
| Healthy | 0–9% | 0% |
| Mild | 10–49% | 25% |
| Moderate | 50–69% | 55% |
| Severe | ≥70% (capped at <100% in this model) | 80% |

These bounds are a synthetic labeling convention adopted for later ML classification work — **not** a clinical diagnostic grading scale. `simulate(stenosis_percentage=...)` accepts any continuous value in `[0, 100)`.

## 8. Simulation output contract

```
SimulationResult
├── metadata            { scenario_name, model_version, model_kind, units }
├── scenario             (the resolved ScenarioParams)
├── parameters           (resolved SI physics values: radii, areas, resistances, period)
├── time                 [s]           -- time series
├── flow                 [mL/s]        -- time series
├── pressure             [mmHg]        -- time series (inlet)
├── pressure_drop         { total, baseline, stenosis_extra }  [mmHg] -- time series
├── velocity              { baseline, stenosis }                [m/s] -- time series
└── summary_metrics      (aggregates: mean/peak/min flow, mean/min/max pressure,
                           mean/peak velocity (baseline & stenosis),
                           mean/max pressure drop (total/baseline/stenosis-extra),
                           stenosis_percentage)
```
Time-series values and summary metrics are always kept in separate containers.

## 9. Validation plan

Implemented in `tests/simulation/` (171 tests as of 2026-10-09). The
validation items below, numbered as in the Phase 2 brief, are each covered there:

1. Healthy stenosis (0%) → effective radius == baseline radius, exactly.
2. Increasing stenosis → strictly decreasing effective radius.
3. Increasing stenosis → strictly increasing resistance.
4. Increasing stenosis, otherwise-identical conditions → strictly increasing mean pressure drop.
5. Flow stays finite and within `[Q_mean(1−A), Q_mean(1+A)]`.
6. `v = Q / A` holds exactly (to floating-point tolerance) at every timestep.
7–8. Determinism / repeatability: identical scenario + parameters → bit-identical output.
9. Waveform peak-to-peak spacing matches `T = 60/HR` within 2%.
10. Increasing mean flow → increasing mean flow output.
11. Stenosis-throat velocity exceeds baseline velocity for the same flow, at every timestep.
12. Post-stent scenario shows lower mean pressure drop and lower stenosis velocity than the matching pre-stent scenario; post-stent output is bit-identical to a plain `simulate()` call at the residual percentage (confirms stenting is a parameter substitution, not a separate code path).
13. All four unit-conversion pairs are reversible within floating-point tolerance.

Plus dedicated numerical-safety tests: every listed invalid input (negative/zero radius, length, heart rate, timestep, duration; stenosis outside `[0,100)`; amplitude outside `[0,1)`; non-positive mean flow/viscosity; stenosis segment longer than the vessel) raises a `ValueError` with a clear message — none silently produces `NaN`/`Inf`.

## 10. Parameter calibration record (2026-08-23)

A dedicated calibration study (Phase 2 review) found that the original defaults
(`baseline_radius_mm=1.5`, `mean_flow_ml_s=4.0`) produced a mathematically
correct but visually implausible peak stenosis-throat velocity (~20 m/s) at
the representative 80%-severity scenario. No equation, resistance formula,
stenosis formula, or velocity formula was changed — the audit confirmed the
model itself was mathematically sound (`v=Q/A` combined with the intended
`r⁻⁴`/`r²` geometry response is exactly what caused the large number).

A parameter sweep over `baseline_radius_mm ∈ {1.5, 1.8, 2.0, 2.2, 2.5}` ×
`mean_flow_ml_s ∈ {1.5, 2.0, 2.5, 3.0, 3.5, 4.0}` (30 combinations × 4
severity classes, all monotonic/deterministic/finite) selected:

```
baseline_radius_mm: 1.5 -> 2.0
mean_flow_ml_s:     4.0 -> 2.0
```

as the calibrated defaults, reducing the severe-scenario peak stenosis
velocity from ~19.8 m/s to ~5.6 m/s while preserving strict monotonic
separation between Healthy/Mild/Moderate/Severe on every measured quantity.

**These remain LITERATURE-INSPIRED / SYNTHETIC EXPERIMENT parameters, chosen
so the illustrative output looks physically plausible for an academic
demonstration — they are not clinically validated, not fit to any patient or
dataset, and must not be presented as measured or clinically accurate
values**, consistent with the non-clinical disclaimer at the top of this
document.
