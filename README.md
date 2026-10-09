# StentGuard

**Intelligent Monitoring of Coronary Blood Flow**

StentGuard is an academic/research software prototype that simulates,
visualizes, and analyzes coronary blood-flow behavior across healthy,
stenosed, and stented scenarios.

> **StentGuard is not a medical device.** It does not diagnose patients,
> does not provide clinically validated predictions, and must never be
> used or presented as a substitute for a qualified clinician's judgment.
> All values are outputs of a simplified, reduced-order simulation.

## What's implemented

StentGuard is a five-layer system, all layers currently implemented and
tested end-to-end:

- **Simulation** (`simulation/stentguard_sim/`) — a physics-inspired,
  purely algebraic reduced-order model (no ODE, no numerical solver) of
  pulsatile flow through a healthy, stenosed, or stented coronary segment.
  Full equations and parameter provenance: `docs/mathematical_model.md`.
  This supersedes the originally drafted 3-node RC-network/pressure-ODE
  model in `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` Sections 10–13.
- **ML** (`ml/stentguard_ml/`, `datasets/stentguard_datasets/`) — a
  synthetic dataset pipeline and a frozen Random Forest classifier
  (flow-state / stenosis-severity, 4 classes). Details: `docs/ml_methodology.md`.
- **Backend** (`backend/app/`) — a FastAPI app exposing REST + a
  WebSocket streaming endpoint over the simulation and ML layers.
  Full reference: `docs/api.md`.
- **Frontend** (`frontend/src/`) — a React + TypeScript + Vite dashboard:
  scenario selection, a live Canvas 2D vessel visualization, time-series
  metrics charts, and an ML prediction panel, all driven by the backend
  above.
- **Reproducibility layer** (`experiments/`) — committed, hash-pinned
  pointer records for the dataset-generation and model-training runs that
  produced the currently-served artifacts (Section 30).
  Results are deterministic for a fixed seed and the pinned library
  versions in `requirements-lock.txt`; metrics reproduce across library
  versions, but artifact hashes and `created_at` timestamps do not.

This is an academic/research prototype: every simulated value, every
prediction, and every metric anywhere in this system is illustrative and
non-clinical (see the disclaimer above and `docs/limitations.md` for the
full, evidence-based boundary of what this system does and does not
establish). No feature described in this README implies clinical validity,
regulatory clearance, or diagnostic accuracy.

The original design-time proposal, including the phased implementation
plan, remains documented in
[`docs/STENTGUARD_ARCHITECTURE_DRAFT.md`](docs/STENTGUARD_ARCHITECTURE_DRAFT.md).
Treat the five as-built documents linked from this README
([`architecture.md`](docs/architecture.md), `api.md`, `ml_methodology.md`,
`simulation_methodology.md`, `limitations.md`) as current where the two
disagree — the draft predates implementation and is kept for historical/
design-rationale context.

## Current capabilities

Every item below is exercised by an automated test (`tests/`, 1552 passing
as of 2026-10-09 — see [Testing](#testing)):

- **Clinical record-keeping** — create/retrieve patients, procedures, and
  vessels (with lesions/stents), and a `MonitoringSession` lifecycle
  (`create` → `start` → `stop`) scoped to a patient/procedure. Starting a
  scenario-bearing `MonitoringSession` also starts a real simulation session
  and links the two — see
  [Clinical + simulation demo walkthrough](#clinical--simulation-demo-walkthrough).
- **Clinical/simulation bridge (Core Phase 2H)** — `GET /procedures/{id}/vessels`
  resolves a procedure's real recorded vessel(s); `GET /monitoring/sessions/
  by-simulation/{simulation_session_id}` answers "which patient/procedure does
  this live simulation belong to" from the simulation side alone, and reports
  `simulation_session_live: false` (never a fabricated `true`) once the
  runtime session it points at is no longer actually running.
- **Scenario registry** — five preset scenarios (`healthy`, `mild`,
  `moderate`, `severe`, `stented`) loaded and schema-validated from
  `config/scenarios/*.yaml` at startup; a malformed file fails fast.
- **Simulation session lifecycle** — start/stop a session over REST
  (`POST /simulation/start`, `POST /simulation/{session_id}/stop`), each
  running the real simulator synchronously and caching its full trajectory.
- **WebSocket streaming** — `WS /simulation/{session_id}/stream` replays a
  session's trajectory at a paced ~25 Hz, with `pause`/`resume`/`stop`
  control messages and automatic cleanup on client disconnect.
- **Derived metrics** — `GET /metrics/{session_id}` reports pressure/flow/
  velocity/resistance summary statistics for a session.
- **ML model serving** — `POST /ml/predict` and the live WebSocket stream
  both score windows against the same frozen, singleton-loaded Random
  Forest; `GET /ml/models` reports its manifest.
- **Dataset metadata** — `GET /datasets` reports the training dataset's
  version, size, and class balance.
- **Experiment records** — committed, SHA-256-pinned reproducibility
  manifests for both the dataset-generation run and the model-training run.
  The hashes identify the exact artifacts that were committed, which were
  produced on Python 3.12.3; a regeneration under `requirements-lock.txt`
  (Python 3.11.9) gives identical metrics but different hashes (see
  "Exact reproduction" below).
- **Feature importance & calibration** — native + permutation feature
  importance and one-vs-rest calibration curves for the frozen model, both
  persisted in the committed experiment record's `metrics.json` and
  rendered as SVG plots.
- **Non-clinical disclaimer, in the UI and in the API** — a dedicated,
  always-rendered `DisclaimerBanner` component in the frontend, plus an
  explicit `disclaimer` field on every prediction-carrying response
  (`POST /ml/predict` and the WebSocket's `ml_prediction`), sourced from one
  canonical backend constant so the two can never drift.

## Repository layout

| Directory | Purpose |
|---|---|
| `simulation/` | Physics-inspired reduced-order coronary blood-flow simulator (protected path — see `docs/limitations.md`) |
| `datasets/` | Dataset schema, windowing/feature-extraction, splitting, and validation for the synthetic dataset pipeline |
| `ml/` | Flow-state / stenosis-severity classification pipeline (training, evaluation, inference, persistence) |
| `backend/` | FastAPI application (REST + WebSocket) |
| `frontend/` | React + TypeScript + Vite dashboard |
| `data/` | Generated/processed synthetic datasets (gitignored, regenerable) |
| `models/` | Trained model artifacts (gitignored, regenerable) |
| `config/` | Scenario and application configuration (protected path) |
| `experiments/` | Committed reproducibility manifests for dataset-generation and model-training runs |
| `scripts/` | CLIs for dataset generation and model training |
| `tests/` | Unit, simulation-validation, dataset, ML, backend, and integration tests |
| `docs/` | Architecture and methodology documentation |

## Getting started

Prerequisites: Ubuntu Linux, Python 3.11 or newer (developed and tested on 3.11.9), Node.js 24.18.0 / npm 11.16.0.

**Backend** (all commands from the repository root):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install fastapi uvicorn[standard] pydantic pydantic-settings pyyaml \
            numpy scikit-learn joblib pyarrow \
            pytest pytest-asyncio httpx hypothesis
uvicorn backend.app.main:app --reload
```

The backend is run directly from source (no `pip install -e .` step) — this
matches how the test suite itself runs (`pyproject.toml`'s
`[tool.pytest.ini_options] pythonpath = ["."]`), and is why every command
above must be run from the repository root, not from inside `backend/`.
Neither `pandas` nor `scipy` is imported by any code path
(`ml/stentguard_ml/features/loader.py` uses `pyarrow` directly, and the
simulator is pure-Python arithmetic) — both were removed from
`pyproject.toml`'s dependency list rather than left as dead declarations.

**Exact reproduction.** On Python 3.11.9, install the full pinned
environment instead of the `pip install` line above:

```bash
pip install -r requirements-lock.txt
```

`requirements-lock.txt` is a full `pip freeze` of the Python 3.11.9
environment the project is developed and demonstrated on (numpy 2.4.6,
scikit-learn 1.9.1, joblib 1.6.0). Regenerating the dataset and retraining
with it produces model hash `6dc2c742…`. The committed experiment record in
`experiments/` was produced on Python 3.12.3 with numpy 2.5.2, scikit-learn
1.9.0 and joblib 1.5.3 (model hash `24f73474…`). Both environments give
identical validation and test metrics; only the serialized artifact hash and
`created_at` timestamps differ.

**Frontend** (from `frontend/`):

```bash
npm install
npm run dev       # Vite dev server, http://localhost:5173
```

The frontend's default `VITE_API_BASE_URL` (`http://localhost:8000`) and the
backend's default CORS allow-list (`http://localhost:5173`) are meant to be
used together unmodified — see `frontend/.env.example` and `.env.example`.

`npm audit` reports 6 remaining findings, all in vite/vitest development
tooling; none ship in the production bundle, and fixing them needs
major-version upgrades (vite 8, vitest 5) that were deliberately deferred
(see `docs/limitations.md`).

## Clinical + simulation demo walkthrough

This is the intended end-to-end demo: a patient and vessel get created,
a scenario-linked `MonitoringSession` starts a real simulation session, and
the frontend renders both the clinical context and the live hemodynamics
from that one linked session.

**Via the UI** (after starting both servers as in [Getting
started](#getting-started)):

1. Open `http://localhost:5173`.
2. In the **Clinical Context** card, enter a label (e.g. "Demo Patient A")
   and click **Create patient** — `PatientHeader` now shows it.
3. Optionally create a procedure and a vessel the same way; add a lesion
   and/or a stent to the vessel to see `VesselSummary` reflect them
   (severity, length, lesion/stent counts). None of this is required to
   start a session — only a selected patient is.
4. In the **Simulation** card, pick a scenario (e.g. "Stented") and click
   **Start Monitoring** (the button relabels itself once a patient is
   selected — with no patient selected it stays **Start** and runs the
   original, non-clinical flow instead). This creates a `MonitoringSession`,
   starts a real simulation session linked to it, and connects the live
   WebSocket stream — the **Live Vessel Monitor** canvas, pressure/flow
   readouts, metrics charts, and ML prediction panel all populate from that
   one real session, and **Monitoring Session** shows its `running` status.
5. Click **Stop** — both the simulation session and the linked
   `MonitoringSession` transition to `stopped` (this reconciliation happens
   for any reason the simulation ends: an explicit Stop, the trajectory
   completing naturally, or a stream error — not just the button).

**Via curl** (same flow, useful for verifying the backend alone):

```bash
PATIENT_ID=$(curl -s -X POST localhost:8000/patients \
  -H "Content-Type: application/json" -d '{"label":"Demo Patient A"}' \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['patient_id'])")

curl -s -X POST localhost:8000/vessels -H "Content-Type: application/json" \
  -d "{\"patient_id\":\"$PATIENT_ID\",\"name\":\"LAD\",\"baseline_radius_mm\":2.0,\"baseline_length_mm\":40.0}"

MON_ID=$(curl -s -X POST localhost:8000/monitoring/sessions \
  -H "Content-Type: application/json" \
  -d "{\"patient_id\":\"$PATIENT_ID\",\"scenario_id\":\"stented\"}" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['session_id'])")

# Also starts a real simulation session and links it -- the response's
# simulation_session_id/ws_url are for that real, already-running session.
curl -s -X POST localhost:8000/monitoring/sessions/$MON_ID/start
```

`MonitoringSession` stores only a pointer (`simulation_session_id`) into
the real simulation runtime — pressure/flow/geometry values are never
duplicated into the clinical tables; the two runtime trees meet through
that one id only (`backend/app/schemas/monitoring.py`'s own module
docstring documents this boundary in full).

## Testing

| Suite | Path | Covers |
|---|---|---|
| Simulation | `tests/simulation/` | Analytical limits, monotonicity, conservation, determinism, numerical safety (`docs/mathematical_model.md` §9) |
| Datasets | `tests/datasets/` | Windowing, feature extraction, splitting, schema/leakage validation |
| ML | `tests/ml/` | Training, model selection, persistence, feature importance, calibration, experiment records |
| Backend | `tests/backend/` | Per-router contract tests, CORS, health, inference validation |
| Integration | `tests/integration/` | Full scenario journeys through the real API (health → scenarios → start → stream → predict → metrics → stop), zero mocking |
| Frontend | `frontend/src/**/*.test.ts(x)` | Component rendering, hooks, API client, WebSocket handling |

```bash
# Backend/ML/simulation (from repository root, venv activated):
pytest

# Frontend (from frontend/):
npm test          # vitest run
npm run typecheck # tsc -b
npm run build     # tsc -b && vite build
```

As of 2026-10-09, `pytest` reports **1552 passed** and `npm test`
(`frontend/`) reports **235 passed** — a snapshot at the time this document
was written, not a guaranteed count going forward.

## ML / evaluation artifacts

| Artifact | Location | Status |
|---|---|---|
| Frozen production model | `models/random_forest_v1/{model.joblib,manifest.json}` | Canonical — gitignored, regenerable via `scripts/train_baseline.py`, re-validated against its manifest on every load |
| Training dataset | `data/processed/0.1.0/medium_seed20260823/{features.parquet,metadata.json}` | Canonical for the model above — gitignored, regenerable via `scripts/generate_dataset.py`, SHA-256-pinned in the model manifest |
| Dataset-generation experiment record | `experiments/exp_0.1.0_medium_seed20260823/` | Committed |
| Model-training experiment record | `experiments/exp_0.1.0_random_forest_v1/` (incl. `plots/`) | Committed |

Full detail, including the actual selection/test metrics and the full
feature-importance/calibration report: `docs/ml_methodology.md`.

## Documentation

| Document | Covers |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | The canonical as-built architecture guide — system overview, diagram, layer-by-layer detail, and the full as-built-vs-draft reconciliation |
| [`docs/mathematical_model.md`](docs/mathematical_model.md) | The physics equations, parameter provenance, validation plan |
| [`docs/simulation_methodology.md`](docs/simulation_methodology.md) | Simulation session lifecycle, streaming, and its link to ML inference |
| [`docs/ml_methodology.md`](docs/ml_methodology.md) | Dataset, features, training/selection methodology, actual results |
| [`docs/api.md`](docs/api.md) | Full REST + WebSocket API reference |
| [`docs/limitations.md`](docs/limitations.md) | Evidence-based catalog of what this system does and does not establish |
| [`docs/demo_script.md`](docs/demo_script.md) | 5-minute live demo walkthrough and likely examiner questions |
| [`docs/STENTGUARD_ARCHITECTURE_DRAFT.md`](docs/STENTGUARD_ARCHITECTURE_DRAFT.md) | Full original architecture and phased plan (design-time document; the docs above are authoritative for as-built behavior) |

## Non-clinical scope

StentGuard is a project/research prototype. It is not FDA/CE cleared, not
intended to be, and must never be used, presented, or marketed as a tool for
diagnosing patients, guiding treatment, or replacing a clinician's judgment.
Every simulated value, every predicted class, and every confidence score in
this system comes from a reduced-order simulation and a classifier trained
solely on that simulation's own synthetic output — never from measured
patient data. See `docs/limitations.md` for the complete, itemized boundary.
