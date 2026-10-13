# Chapter 6 — Implementation

This chapter describes how the design of Chapter 4 and the methods of Chapter 5 were built. Section 6.1 names the technologies and the reason for each choice, and lists the tools the project deliberately does without. Section 6.2 gives the layout of the repository and the seeding of the five demonstration patients. Section 6.3 describes the algorithms of the system one at a time, each with a short excerpt of the code that implements it. The excerpts are copied from the source; the omitted lines are marked with an ellipsis, and imports and most documentation strings are removed.

## 6.1 Technologies used

Table 6.1 lists the technologies with the versions in use. Versions are those pinned in the Python lock file and those installed for the frontend, as recorded in Section 3.2.

*Table 6.1 Technologies, versions and reasons for choosing them.*

| Technology | Version | Role | Reason chosen |
|---|---|---|---|
| Python | 3.11.9 (minimum 3.11) | Simulator, dataset and ML pipeline, backend | Language of the scientific libraries used; the lowest version the project declares |
| NumPy | 2.4.6 | Dependency of scikit-learn | The physics and dataset code use plain lists and the standard library, so the simulator does not need it |
| FastAPI with Uvicorn | 0.141.1 with 0.52.4 | REST and WebSocket API | Request validation and a generated interface description |
| Pydantic with pydantic-settings | 2.13.5 with 2.15.0 | Request, response and stream schemas; settings | Every schema in one place; the stream schema is checked against the frontend's types by a parity test |
| scikit-learn | 1.9.1 | Classifiers, metrics, calibration | The three candidates and their evaluation tools |
| pyarrow | 25.0.1 | Parquet files for the dataset | Columnar storage; imported only on the write path |
| joblib | 1.6.0 | Model serialisation | Stores the frozen model |
| PyYAML | 6.0.3 | Scenario files | Scenarios are data, not code |
| SQLite (`sqlite3`) | standard library | Patients and monitoring history | One local file, no server |
| React with TypeScript | 18.3.1 with 5.9.3 | Dashboard components and hooks | Typed props; the type checker catches many mismatches before the page runs |
| Vite | 5.4.21 | Development server and build | Fast local development and a production build |
| Vitest, Testing Library, jsdom | 2.1.9, 16.3.2, 25.0.1 | Frontend tests | Tests run in a simulated browser environment |
| pytest, pytest-asyncio, httpx, hypothesis | 9.1.1, 1.4.0, 0.28.1, 6.168.0 | Backend, simulation and ML tests | In-process HTTP and WebSocket client; property-based checks |

The project also omits several tools that are common in similar systems, and each omission is deliberate.

- **No object-relational mapper.** The schema has nine tables and the queries are short. Writing them as explicit SQL keeps each statement visible and avoids a mapping layer that would hide the write-throttling rules of Section 4.4.
- **No charting library.** The charts are simple lines with threshold and status markers. Drawing them as inline SVG keeps those markers and the axis break under the project's control, and avoids a dependency whose behaviour would have to be tested.
- **No state-management library.** The dashboard has one active session at a time. The state lives in four hooks, and a shared store would add a second place for that state to change.
- **No CSS framework.** A single stylesheet is enough for the layout, and it avoids a theme that would need to be overridden for the status colours.

## 6.2 Repository layout

The repository is organised by the layers of Section 4.1. The top-level tree, with the purpose of each directory, is as follows.

```
simulation/stentguard_sim/      physics, parameters, solver, scenario presets
datasets/stentguard_datasets/   sampling, windowing, features, splitting, validation
ml/stentguard_ml/               feature loader, training, selection, evaluation, persistence
backend/app/                    routers, schemas, services, core (database, settings)
frontend/src/                   components, hooks, typed API client
config/scenarios/               scenario configuration files
scripts/                        dataset generation, training, demo-patient seeding
models/random_forest_v1/        frozen model artifact (regenerable, not committed)
experiments/                    committed experiment records
tests/                          simulation, datasets, ml, backend, integration
docs/                           documentation, including the report
```

The key modules of the backend are the simulation session store, which caches a run; the stream service, which replays a run over the WebSocket; the healthy reference, which builds the reference scenario; the comparison service, which applies the status thresholds; the progression service, which plans the stent schedule and computes the trend; and the inference service, which loads the frozen model once. The behaviour of each is covered by tests, which Chapter 7 describes.

Five demonstration patients are created by a seeding script, so that the dashboard has realistic cases to show. Each has one 80 % lesion of 6 mm on a 2.0 mm vessel of 40 mm, and differs only in stent effectiveness, so that the stent is the only variable. Patient E also carries a progression. Listing 6.1 gives the five definitions, with Patient E's progression parameters.

**Listing 6.1** Demonstration patient definitions. Patients A to D differ only in stent effectiveness; Patient E adds a sigmoid progression from 0.90 to 0.25 over 120 s.

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```python
DEMO_PATIENTS: tuple[DemoPatient, ...] = (
    DemoPatient("Patient A - well-deployed stent", "DES 3.0x18mm (well deployed)", 0.95),
    DemoPatient("Patient B - typical stent result", "DES 3.0x18mm", 0.85),
    DemoPatient("Patient C - under-expanded stent", "DES 3.0x18mm (under-expanded)", 0.60),
    DemoPatient("Patient D - failing stent", "DES 3.0x18mm (failing)", 0.30),
    DemoPatient(
        "Patient E - progressive restenosis",
        "DES 3.0x18mm (simulated progression)",
        0.90,
        progression_final_effectiveness=0.25,
        progression_duration_s=120.0,
        progression_shape="sigmoid",
    ),
)
```


The script creates a patient, a procedure, a vessel, a lesion and a stent for each definition. It is idempotent: each patient is matched by its label and a marker in the notes field, so running it again creates nothing new. It also renames patients seeded under an earlier label and updates their stent values in place, keeping the same identifiers, so that existing monitoring sessions still refer to the right records.

## 6.3 Important algorithms

Each of the following subsections describes one algorithm of the system and shows the code that implements it. Excerpts are numbered as listings in the order in which they appear.

### 6.3.1 Hagen–Poiseuille resistance

The baseline resistance of the vessel and the additional resistance of the lesion are both computed from the Hagen–Poiseuille form, with the lesion term evaluated at the narrowed radius. The function returns both values, so that the simulator can report the baseline and the lesion pressure drops separately. At zero narrowing the lesion term is exactly zero.

**Listing 6.2** Baseline and lesion resistance, from the Hagen–Poiseuille form (Equations 5.3 and 5.4).

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```python
def baseline_and_stenosis_resistance(
    vessel_length_m: float,
    baseline_radius_m: float,
    stenosis_length_m: float,
    effective_radius_m: float,
    viscosity_pa_s: float,
) -> tuple[float, float]:
    ...
    r_base = poiseuille_resistance(vessel_length_m, baseline_radius_m, viscosity_pa_s)
    r_extra = (
        8.0
        * viscosity_pa_s
        * stenosis_length_m
        / math.pi
        * (1.0 / effective_radius_m**4 - 1.0 / baseline_radius_m**4)
    )
    return r_base, r_extra
```


The second return value is the only place where the narrowed radius enters the resistance. Because the same formula appears in both terms, the healthy vessel and the narrowed vessel are computed by one code path.

### 6.3.2 Stent substitution

A stent is applied as a change of the stenosis percentage, not as a separate computation. The function checks both inputs, and then returns the residual narrowing. Its only other argument is the effectiveness, which defaults to the documented default value.

**Listing 6.3** Stent substitution: the residual narrowing after a stent (Equation 5.10).

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```python
DEFAULT_STENT_EFFECTIVENESS = 0.85
    ...
def apply_stent(pre_stent_stenosis_percentage: float, stent_effectiveness: float = DEFAULT_STENT_EFFECTIVENESS) -> float:
    """residual_stenosis% = pre_stent_stenosis% * (1 - stent_effectiveness)
    ...
    if not (0.0 <= stent_effectiveness <= 1.0):
        raise ValueError("stent_effectiveness must satisfy 0 <= stent_effectiveness <= 1")
    if not (0.0 <= pre_stent_stenosis_percentage < 100.0):
        raise ValueError("pre_stent_stenosis_percentage must satisfy 0 <= value < 100")
    return pre_stent_stenosis_percentage * (1.0 - stent_effectiveness)
```


Because the function validates its inputs before it computes, an invalid effectiveness fails with a message rather than producing a negative or a non-finite narrowing.

### 6.3.3 Healthy reference

The healthy reference is the patient's configuration with the stenosis set to zero, the stent removed and the label changed. Every other field is copied, so the two runs share the same vessel, the same heart rate and the same time grid.

**Listing 6.4** Healthy reference configuration, built from the patient's configuration.

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```python
REFERENCE_LABEL = "Healthy reference (simulated)"
    ...
def healthy_reference_config(config: ScenarioConfig) -> ScenarioConfig:
    ...
    return config.model_copy(
        update={
            "id": f"{config.id}--{REFERENCE_TAG}",
            "label": REFERENCE_LABEL,
            "stenosis": StenosisConfig(severity_pct=0.0, length_mm=config.stenosis.length_mm),
            "stent": StentConfig(present=False),
            "tags": [REFERENCE_TAG],
        }
    )
```


The copy is made with a model copy and an explicit update, so that no other field can change silently. The stenosis length is kept because the validation of a configuration requires the lesion to fit in the vessel, even though it has no effect at zero narrowing.

### 6.3.4 Status thresholds

The comparison status is decided by one function that compares the pressure-drop ratio with two thresholds. The thresholds are module constants, and the status levels are an ordered tuple, so that a higher level always means a more severe status.

**Listing 6.5** Status bands on the pressure-drop ratio (Table 5.5).

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```python
STATUS_LEVELS: tuple[StatusLevel, ...] = (
    STATUS_WITHIN_HEALTHY_RANGE,
    STATUS_DEVIATING,
    STATUS_SIGNIFICANTLY_DEVIATING,
)
    ...
WITHIN_HEALTHY_RANGE_MAX_RATIO = 1.08
DEVIATING_MAX_RATIO = 3.25
    ...
def status_for_pressure_drop_ratio(ratio: float) -> StatusLevel:
    if ratio <= WITHIN_HEALTHY_RANGE_MAX_RATIO:
        return STATUS_WITHIN_HEALTHY_RANGE
    if ratio <= DEVIATING_MAX_RATIO:
        return STATUS_DEVIATING
    return STATUS_SIGNIFICANTLY_DEVIATING
```


The comparisons use less-than-or-equal at each threshold, so a ratio of exactly 1.08 is within the healthy range and a ratio of exactly 3.25 is deviating.

### 6.3.5 Grouped stratified split

The split assigns whole cases, not runs, to the three sets. Within each severity class, the cases are shuffled with a seed derived from the dataset seed and the class name, and the counts for each split come from a largest-remainder allocation. The allocation always sums to the number of cases in the class, so no case is lost or counted twice.

**Listing 6.6** Within-class shuffle, and the largest-remainder allocation of cases to splits (Equation 5.12).

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```python
    for severity_class in sorted(by_class):
        case_ids = sorted(by_class[severity_class])
        rng = _seed_rng(seed, severity_class)
        rng.shuffle(case_ids)
        counts = _largest_remainder_counts(len(case_ids), fractions)
    ...
def _largest_remainder_counts(n: int, fractions: Sequence[float]) -> tuple[int, ...]:
    ...
    raw = [n * f for f in fractions]
    floors = [math.floor(x) for x in raw]
    remainder = n - sum(floors)
    order = sorted(range(len(fractions)), key=lambda i: (-(raw[i] - floors[i]), i))
    counts = list(floors)
    for i in order[:remainder]:
        counts[i] += 1
    return tuple(counts)
```


The largest-remainder allocation first gives each split the whole part of its share, and then gives the remaining cases to the splits with the largest fractional parts. Ties are resolved by the order of the splits, so the result is the same on every run.

### 6.3.6 Windowing

Windows are cut from the simulated trajectory after the warm-up cycles have been removed. The loop advances the window start by one step at a time, and stops when the next window would extend past the end of the trajectory. Only complete windows are kept.

**Listing 6.7** The sliding-window loop. Windows span two cycles and advance by one cycle.

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```python
    t0 = time[0]
    ...
    while True:
        window_start = t0 + k * step_duration_s
        window_end = window_start + window_duration_s
        if window_end > t_last + eps:
            break

        start_idx = _first_index_at_or_after(time, window_start, eps)
        end_idx = _last_index_at_or_before(time, window_end, eps)
        if start_idx is None or end_idx is None or end_idx <= start_idx:
            break
    ...
                n_cycles_in_window=(actual_end - actual_start) / cycle_s,
            )
        )
        k += 1
```


The check that the window end lies within the trajectory, with a tolerance of half a sample, is what makes every window complete. The number of cycles in each window is computed from its actual duration, not from a count of samples.

### 6.3.7 Model selection

Selection picks the candidate with the highest macro-F1 on the validation split, with accuracy as the tie-break. The refit then trains only the winning candidate, with its fixed configuration, on the training and validation splits combined.

**Listing 6.8** Winner by macro-F1 with accuracy as tie-break (Equation 5.14), and the refit on training plus validation (Equation 5.15).

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```python
def _pick_winner(candidates: tuple[CandidateValResult, ...]) -> CandidateValResult:
    ...
    return max(candidates, key=lambda c: (c.val_result.macro_f1, c.val_result.accuracy))
    ...
    X_combined = list(dataset.X_train) + list(dataset.X_val)
    y_combined = list(dataset.y_train) + list(dataset.y_val)

    if selection.winner_name == "logistic_regression":
        pipeline = build_baseline_pipeline()
        pipeline.fit(X_combined, y_combined)
    ...
    if selection.winner_name == "random_forest":
        model = build_random_forest()
        model.fit(X_combined, y_combined)
```


The selection key is a tuple, so Python's maximum compares the macro-F1 first and then the accuracy. Because the maximum returns the first element that reaches the best key, a full tie resolves to the candidate that comes first in the fixed order. The refit uses the same combined arrays for every candidate, and the test split is not referenced anywhere in these functions.

### 6.3.8 Progression plan

The progression is planned once, when a session starts. Each step is a complete simulation with its own effectiveness, and the effectiveness of each step is the largest of three values: the scheduled value at the switch time, the previous value less the largest permitted decrement, and the final value.

**Listing 6.9** Progression plan: one step per heartbeat, limited to one percentage point of residual narrowing per step (Equation 5.22).

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```python
def build_progression_plan(config: ScenarioConfig, spec: ProgressionSpec, run) -> ProgressionPlan:
    ...
    lesion = config.stenosis.severity_pct
    period = 60.0 / config.heart_rate_bpm
    first = run(config)
    ...
    max_de = MAX_STEP_PP / lesion if lesion > 0 else 1.0
    effectiveness = spec.start_effectiveness
    n = 0
    while effectiveness > spec.final_effectiveness + 1e-12:
        start_s = plan.beat_offset_s + n * period
        target = scheduled_effectiveness(spec, start_s)
        effectiveness = max(target, effectiveness - max_de, spec.final_effectiveness)
    ...
        n += 1
    return plan
```


The variable `max_de` converts the one-point limit into a decrease in effectiveness, using the fact that the residual narrowing is linear in effectiveness. The larger of the two candidates wins, so each step takes the smaller of the scheduled decrease and the permitted decrease, and the progression never moves faster than one point per beat.

### 6.3.9 Trend with hysteresis

The trend is the slope of the pressure-drop ratio over the last ten seconds. The direction is then chosen with two thresholds, and a direction that is already set needs only the lower exit threshold to be kept. The time to the next threshold is a straight-line estimate, computed only while the ratio is rising.

**Listing 6.10** Trend direction with hysteresis, and the linear time to the next threshold (Equations 5.24 to 5.26).

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```python
def compute_trend(
    ...
    rate = (r1 - r0) / window
    rising_above = TREND_EXIT_RATE_PER_S if previous == "rising" else TREND_ENTER_RATE_PER_S
    falling_below = -TREND_EXIT_RATE_PER_S if previous == "falling" else -TREND_ENTER_RATE_PER_S
    if rate > rising_above:
        direction: TrendDirection = "rising"
    elif rate < falling_below:
        direction = "falling"
    else:
        direction = "stable"
    ...
    if direction == "rising" and next_threshold is not None:
        seconds = (next_threshold - r1) / rate
    return Trend(direction, rate, window, next_threshold, seconds)
```


The hysteresis works as follows. A direction is entered only when the rate exceeds the entry threshold, and it is left only when the rate falls below the exit threshold. A rate that hovers around the entry threshold therefore cannot switch the label back and forth on every frame.

### 6.3.10 Frontend status-change detection

The alert banner appears when the comparison status changes, and the same list of changes feeds the chart markers. The hook keeps the last status in a reference, so that a change is recorded once, when a new frame arrives with a different status.

**Listing 6.11** Status-change detection in the session trace hook.

The source location of each excerpt is given in Appendix D. Omitted lines are marked with an ellipsis.

```typescript
  useEffect(() => {
    const comparison = latestFrame?.comparison;
    if (!latestFrame || !comparison) return;
    const status = comparison.status;
    const previous = lastStatus.current;
    lastStatus.current = status;
    ...
      if (previous !== null && previous !== status) {
        next = {
          ...next,
          statusChanges: [...next.statusChanges, { t: latestFrame.t, from: previous, to: status, at: new Date().toISOString() }],
        };
      }
      return next;
    });
```


Because the status is stored in a reference rather than in state, a change is compared against the previous frame and not against the render. The list of changes is kept whole, while the trace points are thinned to stay within the memory bound.
