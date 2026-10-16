# StentGuard

**Quick start: run start.bat** on Windows, or ./start.sh on Linux or macOS. The script sets everything up on the first run, starts the app on one port, and opens the dashboard at http://127.0.0.1:8000. The interactive API reference is at http://127.0.0.1:8000/docs. Close the "StentGuard backend" window to stop it.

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
- **Frontend** (`frontend/src/`) — a React + TypeScript + Vite
  patient-first monitoring dashboard: pick a stented patient, start
  monitoring, and watch their vessel, pressure and flow live next to a
  "Healthy reference (simulated)" of the same vessel, with the difference
  shown as numbers and an overall status, plus the ML prediction panel.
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

Every item below is exercised by an automated test: 1,707 backend, simulation
and machine-learning tests (`tests/`) and 399 frontend tests
(`frontend/src/`), all passing as of the single-command release (v1.1) — see [Testing](#testing):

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
- **Continuous WebSocket streaming** — `WS /simulation/{session_id}/stream`
  streams at a paced ~25 Hz with no time limit: after the first pass it
  repeats a whole number of post-warm-up cardiac cycles of the cached
  trajectory, with `t` increasing monotonically and no jump at the loop
  boundary, until the client sends `stop` or disconnects (a disconnect
  stops the session immediately). `pause`/`resume`/`stop` control messages.
  The ML prediction is re-scored on every new feature window.
- **Healthy reference and comparison** — every session also simulates the
  same vessel with 0% stenosis and no stent (through the same simulator
  path). Every stream frame carries that reference's pressure, flow,
  velocity and geometry at the same `t`, plus a `comparison` block:
  pressure and flow difference (absolute and %), pressure-drop ratio, the
  patient's ML class and confidence, and an overall status (*within
  healthy range* / *deviating* / *significantly deviating*) from synthetic,
  non-clinical thresholds (`backend/app/services/comparison.py`). A
  `comparison_status_changed` event is recorded when the status level
  changes.
- **Patient overview + seeded patients** — `GET /monitoring/patient-overview`
  feeds the dashboard's patient list; `scripts/seed_demo_patients.py`
  creates seven synthetic stented patients, Patient A to Patient G.
- **Simulated progression (time-compressed, synthetic)** — a stent can
  carry an optional progression (final effectiveness, duration 30–3600 s,
  linear or sigmoid). Monitoring such a stent precomputes one simulator run
  per heartbeat, each at most 1 percentage point narrower, and streams
  them in turn, switching at the flow minimum of a beat: the narrowing,
  ratio, status and ML class change live. Every frame carries
  `comparison.progression` and a `comparison.trend` (slope of the
  pressure-drop ratio over 10 s and a linear estimate of the time to the
  next threshold); a `trend_warning` event fires when that estimate first
  drops below 30 s. A prescribed schedule, not a biological model.
- **Derived metrics** — `GET /metrics/{session_id}` reports pressure/flow/
  velocity/resistance summary statistics for a session, plus the same
  summary for its healthy reference (`reference`); the dashboard shows the
  two side by side with a difference column.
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

## Development setup (separate frontend dev server)

The quick start above runs the whole app from one port. The steps below are for working on the code: the backend and the Vite dev server run separately, with hot reload.

Prerequisites: Ubuntu Linux, Python 3.11 or newer (developed and tested on 3.11.9), Node.js 24.11.1 / npm 11.6.2 (the versions on which the frontend tests passed on 2026-10-13).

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

## Monitoring walkthrough

The dashboard is a continuous monitor for stented patients, compared live
against a healthy reference of the same vessel.

**1. Seed the patients** (from the repository root, venv active):

```bash
python scripts/seed_demo_patients.py           # idempotent: running it twice creates nothing new
python scripts/seed_demo_patients.py --reset   # removes only the seeded patients and their records
python scripts/seed_demo_patients.py --clean-history  # backs up the database to backups/, then removes
                                                      # all monitoring sessions, measurements, predictions
                                                      # and events; the seeded patients are kept
```

Run `--clean-history` before a demo to start with an empty history. It prints
the row counts before and after, and the backup file it wrote.

This creates seven synthetic patients, each with a procedure, a 2.0 mm x
40 mm LAD vessel, an 80% / 6 mm lesion and a **deployed** stent. Patients
A to D differ only in stent effectiveness: 0.95 (well deployed, 4%
residual), 0.85 (12%), 0.60 (under-expanded, 32%) and 0.30 (failing,
56%). **Patient E - progressive restenosis** starts at 0.90 (8%, within
the healthy range) and has a simulated progression (time-compressed,
synthetic): its effectiveness falls to 0.25 (60% narrowing) over 120
seconds of monitoring, along a sigmoid. **Patient F - slow restenosis**
(0.95 to 0.45 over 300 s, linear) and **Patient G - rapid failure**
(0.88 to 0.20 over 90 s, sigmoid) have simulated progressions too. On a database seeded before
Patient E existed, a re-run adds only Patient E; on one seeded with
Patient E's earlier values (0.85 to 0.25 over 180 s), a re-run updates its
stent in place. They are marked
in `patients.notes` so `--reset` never touches any other patient. They
are named **Patient A** to **Patient G**; a database seeded by an earlier
version under the names "Demo A" to "Demo D" is renamed in place on the
next run (same ids, so history stays attached) rather than duplicated.

**2. In the UI** (after starting both servers as in [Getting
started](#getting-started)), open `http://localhost:5173`:

1. The page opens on the **Patients** list. Each card shows the physics
   status the patient starts with as a badge, Patient E's **progressive**
   tag, the vessel,
   the lesion before the stent, the stent effectiveness, the narrowing left
   after the stent (80% x (1 - effectiveness) for the seeded patients: 4%,
   12%, 32%, 56%), the stent model and its deployment state.
2. Click a patient card. This opens that patient's analysis view and starts
   monitoring straight away: it creates a vessel-linked `MonitoringSession`,
   starts it (which starts the simulation session server-side) and connects
   the live stream. A patient with no vessel or no deployed stent opens with
   the reason shown and **Start Monitoring** disabled.
3. The analysis view shows the stented patient above and the **Healthy
   reference (simulated)** below, both vessels drawn at one shared scale.
   The header carries the overall status, the patient and the elapsed
   monitoring time, and each vessel has its own readings (pressure, pressure
   drop, flow, velocity at the lesion). The **Comparison** panel shows the
   backend's comparison numbers; the pressure, flow
   and velocity-through-the-narrowing charts draw the patient (solid line)
   against the reference (dashed line), and the session-metrics table lists
   patient, healthy reference and difference side by side (pressure, flow,
   velocity, resistance). Flow rate is the model's imposed input, so it is
   the same for both; the stent result shows as pressure drop, resistance
   and velocity through the narrowing.
4. For **Patient E**, the narrowing grows while you watch: the patient
   vessel tightens, the **Deviation from healthy** chart (whole session,
   with a labelled line at each status change) and **Narrowing over time**
   climb, the comparison panel's **Trend** row shows the rate and a linear
   estimate of the time to the next threshold, and when the status changes
   level a banner appears at the top of the monitor until dismissed. In the
   2026-10-13 run: *within healthy range* -> *deviating* at 24.65 s (10.1%
   narrowing), ML healthy -> mild at 40.5 s, a trend warning at 63.8 s, and
   *significantly deviating* at 77.40 s (50.3% narrowing), each status
   change with its own banner; the final 60% is reached at about 120 s and
   then held.
5. Monitoring runs continuously, with no time limit, until you click
   **Stop**, go back with **All patients**, or close the page (the backend
   stops a session whose viewer disconnects). The linked
   `MonitoringSession` is stopped too. After a Stop, **Start Monitoring**
   starts the same patient again.

The dashboard has no form for creating patients, vessels, lesions or stents.
Those records are created through the API (`POST /patients`, `POST /vessels`,
`POST /vessels/{id}/lesions`, `POST /vessels/{id}/stents`) or by the seed
script, and they appear in the patient list.

The scenario presets (`config/scenarios/*.yaml`, `GET /scenarios`,
`POST /simulation/start`) are used by dataset generation and by the test
suite. The dashboard monitors patients, not presets.

**Via curl** (same flow, backend only — after seeding):

```bash
ENTRY=$(curl -s localhost:8000/monitoring/patient-overview \
  | python3 -c "import sys,json;p=json.load(sys.stdin)['patients'][0];print(p['patient_id'],p['procedure_id'],p['vessel_id'])")
set -- $ENTRY

MON_ID=$(curl -s -X POST localhost:8000/monitoring/sessions \
  -H "Content-Type: application/json" \
  -d "{\"patient_id\":\"$1\",\"procedure_id\":\"$2\",\"vessel_id\":\"$3\"}" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['session_id'])")

# Also starts the real simulation session (and its healthy reference) and
# links it -- connect to the returned ws_url to receive frames.
curl -s -X POST localhost:8000/monitoring/sessions/$MON_ID/start
```

`MonitoringSession` stores only a pointer (`simulation_session_id`) into
the real simulation runtime — pressure/flow/geometry values are never
duplicated into the clinical tables; the two runtime trees meet through
that one id only (`backend/app/schemas/monitoring.py`'s own module
docstring documents this boundary in full).

## Ward view

The **Ward** view (header button) monitors every patient with a deployed stent
at once, in one simulated ward. Start it with **Start ward**; the tiles show
each patient's status, narrowing, flow class and a pressure-drop line. Alarms
appear in a bar above the tiles: a **warning** for a patient who is deviating,
a **critical** alarm for one who is significantly deviating. Each alarm needs
an acknowledgement, and sound needs one click on **Enable alarm sound** first.

- Clicking a tile opens that patient's analysis attached to the ward's running
  session. Leaving it keeps the ward running; stop and pause belong to the ward.
- **Silence all for 2 minutes** mutes sound only; alarms stay on screen.
- The ward stops itself after 60 s with no ward page open.

The ward is simulated and is not a clinical alarm system. Rules, limits and
the measurements behind them: `docs/limitations.md` (ward section). Endpoints:
`docs/api.md` (ward endpoints).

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

On machines with limited memory, run pytest one folder at a time (for example `pytest tests/ml -q`) and add up the counts; the folders together make up the full suite.

As of the single-command release (v1.1), `pytest` reports **1707 passed** (Python 3.11.9) and `npm test`
(`frontend/`) reports **399 passed** in 27 files (Node.js 24.11.1, npm 11.6.2; Windows 11) —
a snapshot at the time this document was written, not a guaranteed count going
forward.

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
