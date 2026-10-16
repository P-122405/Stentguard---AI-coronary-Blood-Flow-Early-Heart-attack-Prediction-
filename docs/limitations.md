# StentGuard Limitations

> **Not a medical device.** StentGuard is a non-clinical research and
> educational software prototype. It does not diagnose, does not measure a
> real patient, and must never be presented, used, or marketed as validated
> clinical guidance (see root `README.md` and the disclaimer at the top of
> `docs/mathematical_model.md`). This document catalogs, precisely, what is
> and is not true of the system as currently implemented — every item below
> is grounded in the code, tests, or committed artifacts referenced.

Each item is tagged with its status:

- **Not implemented** — no code exists for this.
- **Implemented, scope-limited** — implemented as designed, but the design
  itself has a stated boundary.
- **Implemented but not fully persisted/validated** — the mechanism exists
  and is tested, but a specific artifact or check is incomplete.
- **Explicitly out of scope** — the architecture defers this to Core/Future.

## Simulation limitations

- **Not CFD** (explicitly out of scope). No spatial velocity/pressure field,
  no mesh, no Navier–Stokes, no turbulence model — see
  `docs/mathematical_model.md` §5.
- **Not a mechanical stent simulation** (explicitly out of scope). No strut
  geometry, deployment mechanics, tissue interaction, thrombosis, or
  endothelialization — `simulation/stentguard_sim/physics/stent.py` applies a
  single scalar parameter substitution only.
- **Single lumped vessel, no branching** (implemented, scope-limited). One
  proximal→stenosis→distal segment; no coronary tree.
- **No incremental/adaptive solver** (implemented, scope-limited). The engine
  computes a scenario's entire trajectory synchronously in one algebraic
  pass (`docs/simulation_methodology.md` §2); there is no ODE integration and
  nothing to "step" — the architecture's incremental-solver framing (Section
  23) does not describe what is actually running.
- **Single-harmonic sinusoidal waveform** (implemented, scope-limited). Not
  fit to any captured or patient-derived waveform.
- **Fixed reference outlet pressure** (implemented, scope-limited). No
  Windkessel element, no distal autoregulation.
- **100% occlusion is unrepresentable** (implemented, scope-limited). Input
  validation rejects `stenosis_percentage >= 100` (division by `r_eff⁴ → ∞`).
- **Not patient-specific, not clinically validated** (explicitly out of
  scope). Passing `tests/simulation/` establishes internal, qualitative
  consistency only (monotonicity, conservation, determinism) — never
  diagnostic accuracy. Absolute magnitudes are illustrative outputs of
  hand-calibrated defaults (`docs/mathematical_model.md` §10), not measured
  or fitted values.

## ML / data limitations

- **Entirely synthetic training data** (implemented, scope-limited). Every
  training row comes from the same deterministic physics engine that the
  model is later asked to classify signals from — there is no external
  validation that these learned decision boundaries would transfer to real
  measured hemodynamic signals. This is a closed-loop synthetic-data
  exercise by architecture design (Section 2), not a claim of external
  validity.
- **Small dataset** (implemented, scope-limited). 2,758 total feature rows
  (1,938 train / 433 val / 387 test) from 280 simulation runs — see
  `docs/ml_methodology.md` §2.
- **Synthetic severity thresholds** (implemented, scope-limited). The four
  class boundaries are a labeling convention chosen for class separation,
  loosely informed by commonly published angiographic conventions — not a
  diagnostic grading system, and not derived from patient outcome data
  (`docs/mathematical_model.md` §7).
- **Linear baseline underperforms substantially** (implemented — an observed
  result, not a defect). Logistic Regression reaches macro-F1 0.573 on
  validation versus 0.860 (Random Forest) and 0.854 (Gradient Boosting) —
  see `docs/ml_methodology.md` §6. This indicates the feature/class
  relationship is not well-approximated by a linear decision boundary in
  this feature space; it does not by itself indicate a labeling or leakage
  error (leakage is separately, mechanically checked — see below).
- **Healthy/mild confusion on the frozen test split** (implemented — an
  observed result). 30 of 387 test rows (all healthy/mild) are misclassified
  by the frozen Random Forest; moderate and severe are perfectly separated
  on this split (`docs/ml_methodology.md` §6, confusion matrix). This is the
  actual behavior of the shipped artifact, not illustrative.
  - *Observed example — stented preset (verification run 2026-10-08).* The
    `stented` preset (80% stenosis, stent effectiveness 0.85, so 12%
    residual) is labelled `mild` by `classify_severity()` but is predicted
    `healthy` at about 68% confidence (0.677) by the served model, because
    12% sits just above the 10% healthy/mild cut-off. This is an instance of
    the confusion above, not a separate defect; the model was not retrained
    to change it.
- **Leakage exclusion is mechanical, not just documented** (implemented).
  `stenosis_percentage` and other ground-truth-derived columns are checked
  by `datasets.stentguard_datasets.validation.check_leakage_columns` at
  dataset-build time — a leaked column raises `ValueError` rather than
  silently training on it.

## Validation / evaluation limitations

- **Single train/val/test split** (implemented, scope-limited). One
  seeded split (`seed=20260823` for the dataset, `random_state=0` for every
  model); there is no cross-validation or multi-seed variance estimate
  reported anywhere in this repository.
- **Test evaluated exactly once, by design** (implemented — a deliberate
  guarantee, not a limitation of rigor). `dataset.test` is read only after
  `select_best_candidate` has already fixed the winner using `val` alone —
  see `docs/ml_methodology.md` §6. This prevents test-set leakage into model
  selection, but also means there is only one test-set number, not a
  distribution.
- **Feature-importance/calibration analysis is now fully persisted in the
  committed experiment record (RESOLVED, Phase 10 Step 3)** (implemented).
  `ml.stentguard_ml.evaluation.importance`/`calibration` are implemented and
  unit-tested; their SVG renderings are committed
  (`experiments/exp_0.1.0_random_forest_v1/plots/{feature_importance,calibration}.svg`).
  Through Phase 9, the committed `metrics.json` predated the capability that
  persists these two sections and contained only `selection_metric`,
  `tie_break_metric`, `selected_candidate`, `candidates_val_metrics`,
  `final_test_metrics`, `split_counts`. Phase 10 Step 3 regenerated the
  canonical `metrics.json` via the existing, unmodified
  `ml.stentguard_ml.experiment_record.write_experiment_record` function
  against the frozen model and validation split — it now also contains
  `feature_importance` and `calibration`, verified byte-for-value identical
  to an independent recomputation and to the values behind the already-committed
  plots. All six pre-existing fields were preserved exactly; nothing was
  retrained, and no other frozen artifact changed.
- **Calibration figures are in-sample, and the UI confidence is
  uncalibrated** (implemented, scope-limited). The stored Brier scores and
  reliability curves score the served model — the winner refit on
  train + validation — against the validation split, i.e. on data it was
  trained on. They are optimistic and are not evidence of calibration on
  unseen data. The confidence shown in the UI/API is an uncalibrated forest
  vote share (`predict_proba` of the predicted class, averaged over 300
  trees). The test split was deliberately not reused to recompute them
  (`docs/ml_methodology.md` §7).
- **No held-out physiological ground truth** (explicitly out of scope). All
  metrics measure agreement with the simulator's own synthetic labels, never
  against a real diagnostic outcome.

## API / backend limitations

- **No authentication or authorization** (implemented, scope-limited — by
  design, not omission). Every endpoint in `docs/api.md` is open; this
  matches the architecture's non-goal of "no multi-user production system"
  for MVP/Core.
- **No rate limiting** (not implemented). Nothing prevents request flooding
  at any endpoint, including `POST /simulation/start` (which runs a real
  simulation per call — cheap, but unbounded).
- **In-memory session/model state only** (implemented, scope-limited). The
  `SimulationSessionStore` and the `InferenceService` singleton both live in
  process memory; a backend restart loses every active session (Section 29
  scopes persistence to Core, not MVP).
- **No production concurrency hardening** (implemented, scope-limited). The
  session store relies on Python's GIL for dict-operation safety, not
  explicit locking — accepted for a single-process MVP, not a
  production-concurrency guarantee (`docs/simulation_methodology.md` §7).
- **Prediction-carrying API responses now carry an explicit disclaimer field
  (RESOLVED, Phase 10 Step 2)** (implemented). Section 6/38 require the
  non-clinical disclaimer to "appear in ... API responses that carry a
  prediction" — previously unmet, tracked here as an open gap through Phase
  9. Both `MLPredictResponse` (`POST /ml/predict`) and `MLPredictionFrame`
  (the WebSocket stream's `ml_prediction`) now carry a `disclaimer` field,
  always populated from the single canonical
  `backend.app.schemas.inference.NON_CLINICAL_DISCLAIMER` constant both
  import — see `docs/api.md` and `docs/architecture.md` §16.C for the full
  contract and test coverage.

## Frontend limitations

- **No charting library** (implemented, scope-limited — a deliberate
  choice, not a gap). `MetricsPanel`'s time-series charts are hand-rolled
  inline SVG; `package.json` has no chart library installed (Recharts is
  listed only as an aspirational Section 33/34 technology choice, never
  adopted).
- **No client-side state-management library** (implemented, scope-limited).
  Plain React hooks/state throughout; Zustand is similarly aspirational
  (Section 33/34), never installed.
- **ML panel shows only the latest live prediction** (implemented,
  scope-limited). `MLPredictionPanel` displays `latestFrame.ml_prediction`
  as delivered by the WebSocket stream — there is no historical
  prediction-over-time chart.
- **No browser end-to-end testing** (explicitly out of scope for
  MVP/Core). Playwright is named "(Advanced scope)" in Section 35 and is not
  installed or configured anywhere in this repository.

## Deployment / operational limitations

- **No containerization** (explicitly out of scope for MVP). No
  `Dockerfile`/`docker-compose.yml` exists.
- **No relational database for the MVP simulation/ML surfaces**
  (explicitly out of scope for MVP). Scenario/dataset/model state stays
  filesystem-based (YAML scenarios, Parquet datasets, joblib models, JSON
  manifests); `SimulationSessionStore`/`InferenceService` remain in-memory
  singletons, not SQLite-backed. The Core clinical/monitoring layer (below)
  is the part of Section 43 that did move to SQLite — this line no longer
  describes the whole backend.
- **Single-process, dev-server-oriented** (implemented, scope-limited). The
  backend is intended to be run via `uvicorn` directly and the frontend via
  Vite's dev server; there is no production build/deployment configuration
  in this repository.
- **Dependency deprecation warnings present** (implemented — an observed,
  non-blocking condition). The installed `numpy`/`joblib` combination
  (`numpy 2.5.2`, `joblib 1.5.3`) emits a `DeprecationWarning` on every model
  load (`array.shape = self.shape` inside `joblib.numpy_pickle`) and
  `starlette.testclient` emits a deprecation notice about `httpx`. Both are
  test-time warnings from third-party libraries, not StentGuard code, and do
  not currently fail any test.

- **6 open `npm audit` findings, all in development tooling** (explicitly
  deferred). They are in vite/vitest and their transitive dependencies
  (esbuild, vite-node, @vitest/mocker, tinypool); none ship in the
  production bundle, which contains only react/react-dom. Fixing them
  requires major-version upgrades (vite 8, vitest 5) that were deliberately
  deferred.

## Reproducibility / frozen-artifact constraints

- **`models/`, `data/generated/`, `data/processed/` are gitignored and
  regenerable, never committed** — reproducibility is via the committed
  `experiments/*/manifest.json` records (SHA-256-pinned pointers), not via
  committing the artifacts themselves.
- **`experiments/` and `config/scenarios/` are committed and are the
  reproducibility/input source of truth.** Regenerating the dataset or
  retraining the model requires explicitly running
  `scripts/generate_dataset.py` / `scripts/train_baseline.py` — nothing in
  the serving or documentation path does this implicitly or silently.
- **Committed hashes come from a different environment than the
  lockfile** (implemented, scope-limited). The committed experiment record
  was produced on Python 3.12.3 with numpy 2.5.2, scikit-learn 1.9.0 and
  joblib 1.5.3 (model hash `24f73474…`). `requirements-lock.txt` pins the
  Python 3.11.9 environment the project is developed and demonstrated on
  (model hash `6dc2c742…`). Both give identical validation and test
  metrics; only the serialized artifact hash and `created_at` timestamps
  differ.
- **`load_model` re-validates on every load** (implemented). A loaded
  model's feature schema, `n_features_in_`, and checked hyperparameters must
  match its manifest, or loading fails loudly (`ml.stentguard_ml.persistence`).

## Core clinical/monitoring layer limitations

- **Recorded lesion/stent metadata now drives the simulated physics (Core
  Phase 2I, `backend/app/services/clinical_scenario.py`) — this supersedes
  the earlier Phase 2H boundary** (implemented). A `MonitoringSession`
  created with a `vessel_id` (mutually exclusive with `scenario_id` — a
  request carrying both is rejected with 422) derives its `ScenarioConfig`
  directly from that vessel's own recorded rows at start time:
  `vessels.baseline_radius_mm`/`baseline_length_mm` map straight to
  `ScenarioConfig.vessel`; the **most recently created lesion** (by
  `created_at`, `rowid`-tiebroken) supplies `stenosis.severity_pct`/
  `length_mm` (no lesion recorded → an honest 0%-stenosis healthy baseline,
  never a fabricated row); the **most recently created *deployed* stent**
  supplies `stent.effectiveness` (a `planned`/`retrieved` stent is ignored;
  a deployed stent with no recorded effectiveness falls back to the
  existing named constant `physics.stent.DEFAULT_STENT_EFFECTIVENESS`,
  0.85, tagged `"fallback"` rather than `"clinical"` so the two are always
  distinguishable). Multiple lesions/stents are a *selection*, never an
  aggregation — verified end-to-end by
  `tests/integration/test_clinical_simulation_integration.py`'s causality
  tests (e.g. changing a vessel's recorded lesion severity between two
  monitoring sessions changes the resulting real `SimulationSession`'s
  `stenosis_percentage` by exactly the expected amount) and by a manual
  browser/API E2E pass against the real on-disk SQLite database. The
  **standalone `scenario_id` path is unchanged and still available** — a
  `MonitoringSession` created with `scenario_id` (no `vessel_id`) still
  runs one of the five fixed `config/scenarios/*.yaml` presets exactly as
  before this phase.
  - **Still not modeled, unchanged from before**: `lesions.location_frac`
    and `stents.location_frac` are persisted (for display only) but never
    read into `ScenarioConfig` — the 0D physics engine has no
    position-along-vessel concept for either a stenosis or a stent (see
    `docs/mathematical_model.md` §4). This is the same boundary the
    superseded bullet above described; only the "clinical values never
    reach the physics at all" claim was stale, not the location-fidelity
    boundary.
  - **UI gap, not a backend limitation**: `ClinicalContextPanel`'s "Add
    stent" form requires a numeric `effectiveness` client-side
    (`Number.parseFloat` + range check) and has no way to submit one with
    the field left empty — a NULL-effectiveness deployed stent (and its
    documented 0.85 fallback) can currently only be created via a direct
    API call or the automated test suite, not through this browser form.
- **`MonitoringSession` and `SimulationSession` are pointers, never
  duplicated data** (implemented). `backend/app/schemas/monitoring.py`'s
  `MonitoringSession` carries only `simulation_session_id`; it stores no
  pressure/flow/geometry field itself, and `StreamFrame` carries no
  patient/procedure field — verified directly in
  `tests/integration/test_clinical_simulation_integration.py`.
- **`SimulationSessionStore` is in-memory; a `MonitoringSession` can
  outlive it** (implemented, scope-limited). A backend restart empties the
  in-memory store while the
  persisted `MonitoringSession` row remains — `GET /monitoring/sessions/
  by-simulation/{id}`'s own `simulation_session_live: false` is the
  explicit, non-error signal for this "stale" case.
- **No write endpoint for measurements/predictions/events** (implemented,
  scope-limited). The only production writer is the WS stream's own
  `_record_monitoring_snapshot` (`backend/app/services/
  simulation_stream.py`), gated on a session having a linked
  `MonitoringSession`; there is no REST path for a client to record one
  directly.

## Continuous monitoring and healthy-reference limitations

- **Without a simulated progression, continuous streaming repeats a
  steady state** (implemented, scope-limited). After the first pass, the
  stream replays a whole number of cardiac cycles of the same cached 10 s
  trajectory. That is exact for this model (every quantity is periodic in
  the flow waveform), but it means a long session shows the same beats
  over and over: no drift, no heart-rate change. Only a stent with a
  simulated progression (next section) changes during a session.
- **Without a progression, ML re-scoring returns the same answer**
  (implemented, scope-limited). The prediction is re-scored once per new
  feature window for the whole session, but every window of a periodic
  trajectory has the same features, so the class and confidence do not
  change within such a session.
- **Without a progression, the overall status is constant within a
  session** (implemented, scope-limited). It is decided by the
  patient/reference pressure-drop ratio, which equals the resistance ratio
  and does not vary over the cardiac cycle. A `comparison_status_changed`
  event therefore records at most one level per such session (at session
  start, when the patient starts outside the healthy range).
- **Status thresholds are synthetic and geometry-dependent** (implemented,
  scope-limited). The 1.08 / 3.25 ratio thresholds are the default demo
  vessel's ratios (2.0 mm x 40 mm, 6 mm lesion) at the synthetic 10% and
  50% class boundaries. For another vessel or lesion length the same ratio
  corresponds to a different narrowing. They are not clinical thresholds.
- **Flow difference is always zero** (implemented, scope-limited). Flow is
  the imposed input of this 0D model, identical for patient and reference;
  only pressure (and stenosis velocity) can differ. The flow difference is
  reported, not hidden, but it carries no information.
- **Pressure differences are small in absolute terms** (implemented, an
  observed result). The inlet pressure is the fixed 60 mmHg outlet
  pressure plus a small drop, so even the failing demo stent (56% residual)
  differs from the reference by about 1.8 mmHg at peak flow. The
  pressure-drop ratio is the informative number.
- **The healthy reference is a simulated comparator, not a population
  norm** (implemented, scope-limited). It is the same vessel simulated
  with 0% stenosis and no stent — never real patient data — and is
  labelled "Healthy reference (simulated)" everywhere.
- **One vessel per patient on the dashboard** (implemented, scope-limited).
  The patient list and Start Monitoring use each patient's most recently
  created vessel; other vessels are not offered.
- **No reconnect grace period** (implemented, by design). A disconnect
  stops the session (and its monitoring session) immediately; a page
  reload starts a new session rather than resuming the old one.
- **Stented-preset boundary case** — see the ML section above: a 12%
  residual is labelled mild but predicted healthy (~68%); the comparison
  status for the same vessel is "deviating" (ratio 1.10, just above the
  1.08 threshold), so the ML panel and the comparison panel can disagree
  for this case.

## Simulated progression limitations

The "Simulated progression (time-compressed, synthetic)" feature
(`backend/app/services/progression.py`; seeded as Patient E).

- **A prescribed synthetic schedule, not a biological model**
  (implemented, by design). The stent's effectiveness follows a linear or
  sigmoid curve from a recorded starting value to a recorded final value.
  Nothing about restenosis is modelled: no neointimal growth, no
  inflammation, no remodelling, no dependence on the patient, the stent
  or the flow. The curve's shape and end point are inputs, not outputs.
- **The time scale is arbitrary** (implemented, by design). Real in-stent
  restenosis develops over weeks to months; here it is compressed into a
  monitoring session (30 s to 1 hour; 120 s for Patient E) purely so it can
  be watched. The seconds on screen say nothing about real timing.
- **Stepwise, one step per heartbeat** (implemented, scope-limited). Each
  step is a separate steady run of the simulator; the residual narrowing
  changes by at most 1 percentage point per step, and steps switch at the
  flow minimum of a beat so the switch adds no visible glitch. A schedule
  too fast for that is stretched (it finishes later than requested) rather
  than jumped.
- **ML is scored on the step at the window's end** (implemented,
  scope-limited). A feature window spans two beats, which during a
  progression can belong to two steps up to 1 point apart; the window is
  scored as the steady-state step active at its end, not on the exact
  streamed mixture.
- **The trend estimate is a linear extrapolation with no validated
  predictive value** (implemented, scope-limited). It is the slope of the
  pressure-drop ratio over the last 10 simulated seconds, extended in a
  straight line to the next threshold. It knows nothing about the schedule
  and is wrong whenever the curve bends: on Patient E it said 28 s at
  63.8 s and the crossing came 13.6 s later. The `trend_warning` event (the
  first time the estimate drops below 30 s, once per threshold per session)
  is a demonstration alert, not a prediction or a clinical alarm.
- **Patient E's physics status starts "within healthy range"**
  (implemented, an observed result). Its starting effectiveness of 0.90
  leaves 8% narrowing (ratio 1.06, under 1.08), so during its progression
  the physics status changes twice: to deviating at 10.3% narrowing and to
  significantly deviating at 50.3%. The ML class moves healthy -> mild (at
  15.9%) -> moderate (at 49.8%). It never reaches severe (its final
  narrowing is 60%; the severe class starts at 70%).
- **Alerts are per browser view** (implemented, scope-limited). The
  dashboard's alert banners come from the status changes the open page has
  seen; a status change while no page is open is still recorded as an
  event, but no banner is shown for it later.

## Clinical / generalization limitations

- **Non-clinical by construction** (explicitly out of scope, structurally
  enforced). See the disclaimer at the top of this document and the
  disclaimer/§5 of `docs/mathematical_model.md`.
- **Simulated Pressure Ratio (SPR) is not built** (explicitly out of scope).
  Section 17 defers SPR regression to Core; no code, schema, or dataset
  column for it exists in this repository today. The SPR/FFR terminology
  distinction in the architecture draft therefore currently applies to no
  shipped feature.
- **Severity thresholds are not diagnostic** (implemented, scope-limited).
  Restated from `docs/mathematical_model.md` §7 — loosely informed by
  published angiographic conventions, adapted purely as a synthetic
  labeling convention.

## Blood-flow animation limitation

- The vessel animation shows the cross-section mean velocity, computed as flow divided by the local lumen area (Q / (π r²)). It is not a resolved velocity profile, and it does not show recirculation or turbulence; it is slowed by a fixed factor of 10 for visibility.

## Ward limitations

- **Simulated, not clinical.** The ward has synthetic patients and simulated alarms, and it says so on screen. It is not a clinical alarm system, has no regulatory status, and must not be used to watch a real patient.
- **Alarm rules are plain thresholds.** A patient gets a warning when the backend status is `deviating` and a critical alarm when it is `significantly deviating`. There is no hysteresis, delay or persistence filter, so a reading that hovers at a boundary can raise and clear an alarm more than once. A worsening raises a new critical even if the warning was acknowledged; an improvement clears the alarm and raises a warning if the patient is still deviating.
- **Sound depends on the browser.** Sound starts only after the user clicks "Enable alarm sound" (browsers block autoplay). Some browsers do not provide Web Audio, and then alarms show on screen only. Sound plays only while a ward page is open. Background tabs slow timers, so the tab-title flash and the repeating tone may run at a lower rate in a hidden tab.
- **Silencing mutes sound only.** "Silence all for 2 minutes" stops chimes and the repeating tone for that period. Alarms stay visible and announced to assistive technology. Alarms raised during the silence do not sound, even after it ends, unless they are critical and still unacknowledged when the silence ends.
- **Desktop notifications** need the user's permission and an operating system that allows them. They are sent only for a new critical alarm while the tab is hidden.
- **The ward runs while a page is open.** Any open ward page counts as a viewer, so the 60-second idle stop starts only when the last one closes. A patient analysis opened from a tile is attached to the ward's session and does not keep the ward running by itself.
- **Scale was measured for seven patients, on one machine.** A 300 s run with seven patients and a per-patient stream open for each used 98% of one CPU core on average; a 120 s repeat used 96%; the ward viewer alone for 120 s used 86%. Every patient's ML window kept advancing (372 windows each in 300 s, a window about every 0.8 s, longest gap 1.4 s). Scoring is one prediction per completed window: there is no batching in the code, so there was no batching to switch off. Five-patient runs earlier measured 18% and 34%, which the seven-patient figures do not match, and the difference was not explained.
- **Layout was checked at 1920×1080 and 1366×768** (light and dark themes). Phone widths were not checked for the ward view.
