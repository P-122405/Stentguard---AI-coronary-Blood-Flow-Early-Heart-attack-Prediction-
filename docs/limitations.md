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
- **Feature-importance/calibration analysis exists as code but is not fully
  persisted in the committed experiment record** (implemented but not fully
  persisted). `ml.stentguard_ml.evaluation.importance`/`calibration` are
  implemented, unit-tested, and their SVG renderings are committed
  (`experiments/exp_0.1.0_random_forest_v1/plots/{feature_importance,calibration}.svg`).
  However, the committed `experiments/exp_0.1.0_random_forest_v1/metrics.json`
  does **not** contain the underlying numeric importance/calibration values
  (only `selection_metric`, `tie_break_metric`, `selected_candidate`,
  `candidates_val_metrics`, `final_test_metrics`, `split_counts`) — the
  numbers behind the two SVG plots are reproducible from code
  (`ml.stentguard_ml.experiment_record._compute_importance_and_calibration`)
  but are not currently readable from the committed JSON record itself. This
  is flagged here rather than assumed fixed by the presence of the plots.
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
- **Prediction-carrying API responses do not carry an explicit disclaimer
  field** (a real, currently-open gap — implemented but not fully compliant
  with the architecture's own stated requirement). Section 6/38 state the
  non-clinical disclaimer "must appear in ... API responses that carry a
  prediction." Neither `MLPredictResponse` (`POST /ml/predict`) nor
  `MLPredictionFrame` (the WebSocket stream's `ml_prediction`) carries a
  disclaimer string or field today — the disclaimer text exists only in the
  FastAPI app's OpenAPI `description` (visible at `/docs`/`/openapi.json`)
  and in the frontend's dedicated `DisclaimerBanner` component. This is
  documented here as a known compliance gap against the architecture's own
  requirement, not silently treated as satisfied. Closing it is a backend
  schema change and is out of scope for a documentation-only pass.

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
- **No relational database** (explicitly out of scope for MVP). All
  persistent state is filesystem-based (YAML scenarios, Parquet datasets,
  joblib models, JSON manifests); SQLite is Core scope, not built.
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
- **`load_model` re-validates on every load** (implemented). A loaded
  model's feature schema, `n_features_in_`, and checked hyperparameters must
  match its manifest, or loading fails loudly (`ml.stentguard_ml.persistence`).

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
