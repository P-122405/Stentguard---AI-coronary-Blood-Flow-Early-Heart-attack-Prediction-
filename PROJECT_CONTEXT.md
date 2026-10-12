# StentGuard — Project Context

> Generated from a full read-through of the repository (every file under
> `backend/`, `simulation/`, `datasets/`, `ml/`, `frontend/src/`, `scripts/`,
> `config/`, plus `docs/*.md` and `README.md`) as of 2026-10-08, branch
> `core-development`. Not a substitute for `docs/architecture.md` (the
> project's own canonical as-built reference) — this file is a navigation
> aid and an honest snapshot, cross-checked against the code itself.

## 1. What this project does

StentGuard is a non-clinical academic/research prototype that simulates
pulsatile blood flow through a healthy, stenosed, or stented coronary
vessel segment using a reduced-order (0D, purely algebraic) physics model,
classifies the resulting flow signal into one of four synthetic severity
classes with a trained Random Forest, and streams both the simulation and
the ML prediction to a React dashboard over a FastAPI REST + WebSocket
backend. A separate "clinical" layer lets a user record synthetic
patients/procedures/vessels/lesions/stents in SQLite and derive a
patient-specific simulation from that recorded data instead of a preset
scenario. The dashboard is a patient-first, continuous monitor: a
stented patient's live pressure, flow and vessel shape are streamed
without a time limit next to a "Healthy reference (simulated)" of the
same vessel, with backend-computed differences and an overall status.
**It is explicitly not a medical device**: every simulated
value, every prediction, and every "clinical" record is synthetic,
non-clinically-validated, and the codebase enforces a non-clinical
disclaimer end-to-end (UI banner, every prediction-carrying API field,
every methodology doc).

## 2. Tech stack and key dependencies

**Backend / ML / simulation** (Python 3.11 or newer — developed and tested on 3.11.9; see `pyproject.toml`):
- `fastapi>=0.110`, `uvicorn[standard]>=0.27` — HTTP + WebSocket server
- `pydantic>=2.6`, `pydantic-settings>=2.2` — schemas and settings
- `scikit-learn>=1.4` — RandomForestClassifier (+ LogisticRegression/
  GradientBoostingClassifier as evaluated-but-not-shipped alternatives)
- `numpy` — not directly imported anywhere (the simulator is pure-Python
  arithmetic), but kept as a direct dependency: it's a transitive
  requirement of scikit-learn, and `ml/stentguard_ml/persistence.py`
  reads its installed version via `importlib.metadata` into the model
  manifest
- `pyarrow>=15.0` — Parquet I/O for `features.parquet`/`raw.parquet`
- `joblib>=1.3` — model (de)serialization
- `pyyaml>=6.0` — scenario config files
- Dev/test: `pytest>=8.0`, `pytest-asyncio`, `httpx` (FastAPI `TestClient`),
  `hypothesis`, `ruff`, `black`, `mypy`, `pre-commit`
- Persistence: stdlib `sqlite3` only — no ORM, no migration framework
  (one hand-written `ALTER TABLE` migration list in `backend/app/core/db.py`)

**Frontend** (`frontend/package.json`):
- `react ^18.3.1`, `react-dom ^18.3.1`
- `vite ^5.4.0`, `@vitejs/plugin-react ^4.3.1`, `typescript ^5.5.3`
- `vitest ^2.1.8`, `@testing-library/react ^16.0.1`, `jsdom ^25.0.1`
- **No chart library, no state-management library, no CSS framework** —
  all deliberate: charts are hand-rolled inline SVG (`MetricsPanel.tsx`),
  canvas drawing is hand-rolled Canvas 2D (`VesselCanvas.tsx`), state is
  plain React hooks (no Redux/Zustand despite being named "aspirational"
  in an early design doc), styling is one `index.css` file.

**Prerequisites** (from README): Python 3.11 or newer (developed and tested on 3.11.9), Node.js 24.18.0 / npm 11.16.0.

## 3. Folder structure

```
backend/app/
  main.py                 FastAPI app, router registration, CORS, lifespan startup validation
  core/
    settings.py            Pydantic-settings: CORS origin list from STENTGUARD_CORS_ORIGINS
    db.py                  sqlite3 connection singleton + schema DDL + one migration
  api/                      One router module per resource (see §5 for routes)
  schemas/                  Pydantic request/response models, 1:1 with api/ modules
  services/                 Business logic + repositories + process-wide singletons ("get_x()")

simulation/stentguard_sim/   PROTECTED PATH — the only physics in the repo
  parameters.py            ScenarioParams dataclass (clinical units, validated)
  units.py                 SI <-> clinical unit conversions (the only place allowed to convert)
  physics/                  geometry.py, resistance.py (Hagen-Poiseuille), waveform.py (sinusoid), stent.py (scalar substitution)
  solver.py                run_simulation(): one-shot algebraic trajectory computation
  results.py                SimulationResult / summary metrics
  vessel_state.py          Canonical 3-node VesselState + the vessel_state_from_result adapter
  vessel_geometry.py       Centerline + upper/lower boundary polyline geometry engine
  stenosis_profile.py      Smooth cosine-taper radius profile across a lesion
  dense_vessel_state.py    21-node dense VesselState for rendering (composes the three above)
  scenarios/presets.py     SEVERITY_CLASSES, simulate()/simulate_after_stent(), classify_severity()
  validation/checks.py     Small pure predicates reused by tests/dataset QA

datasets/stentguard_datasets/   Dataset schema/pipeline (depends on simulation/, not on backend/ or ml/)
  schema.py                 RAW/FEATURE/METADATA column contracts + LEAKAGE_COLUMNS
  windowing.py              Warm-up removal + fixed sliding-window extraction
  features.py               Per-window feature statistics (mean/std/pulsatility index)
  sampling.py                Deterministic seeded scenario sampling (standalone + stent pairs)
  splitting.py              Grouped, stratified train/val/test split (largest-remainder apportionment)
  manifest.py               run_id/case_id hashing + metadata record builder
  validation.py              12 mechanical dataset-integrity checks + validate_dataset() aggregate

ml/stentguard_ml/              ML pipeline (depends on datasets/ and simulation/)
  features/loader.py         Joins features.parquet + metadata.json -> LoadedMLDataset; MODEL_FEATURE_COLUMNS (17 features)
  training/                  baseline.py (LogReg), random_forest.py, gradient_boosting.py — each independent, fixed hyperparameters
  training/model_selection.py  select_best_candidate (val only) -> refit_winner_on_train_and_val -> evaluate_refit_winner_on_test
  evaluation/metrics.py       Shared sklearn-metrics scoring layer
  evaluation/importance.py   Native + permutation feature importance (validation split only)
  evaluation/calibration.py  One-vs-rest reliability curves + Brier score (validation split only)
  evaluation/plots.py         Hand-rolled SVG renderer (no plotting library dependency)
  persistence.py              save_model/load_model + ModelManifest sidecar JSON
  experiment_record.py        Writes experiments/exp_<dataset_version>_<model_version>/{manifest,metrics}.json

backend ↔ simulation bridge (not a separate package, but a real seam):
  backend/app/services/clinical_scenario.py   Vessel+Lesion+Stent SQLite rows -> ScenarioConfig
  backend/app/services/vessel_geometry_payload.py  SimulationSession -> wire-format VesselGeometryPayload
  backend/app/services/simulation_stream.py   Continuous WebSocket stream (whole-cycle loop) + reference/comparison
                                               frame blocks + throttled SQLite monitoring writes + stop-on-disconnect
  backend/app/services/healthy_reference.py   ScenarioConfig -> same vessel, 0% stenosis, no stent
  backend/app/services/comparison.py          Comparison arithmetic + synthetic status thresholds (named constants)
  backend/app/services/progression.py         Simulated progression (time-compressed, synthetic): schedule, per-heartbeat step plan, trend
  backend/app/services/patient_overview.py    Patient list rows for GET /monitoring/patient-overview

frontend/src/
  main.tsx, App.tsx          Entry point + top-level layout (Disclaimer, StatusOverview, SimulationPanel)
  api/client.ts               Typed fetch wrapper for the MVP (non-clinical) backend routes
  api/coreClient.ts           Typed fetch wrapper for the Core (patient/clinical) backend routes
  api/types.ts, coreTypes.ts  TypeScript mirrors of the Pydantic schemas, field-for-field
  api/wsUrl.ts                Resolves a (possibly relative) ws_url against VITE_API_BASE_URL
  hooks/useSimulationStream.ts  Raw WebSocket lifecycle + StreamFrame runtime validation
  hooks/useSimulation.ts       Session state machine (idle/connecting/running/paused/stopping/stopped/error) that attaches to server-started sessions
  hooks/useMetricsHistory.ts   Accumulates bounded StreamFrame history (600 pts) + fetches GET /metrics once per session
  components/SimulationPanel.tsx   Two views: patient list -> click a card -> per-patient analysis (auto-starts; stented patient and healthy reference side by side)
  components/PatientList.tsx       Patient list (vessel, lesion, stent model/effectiveness/deployment state, monitorability)
  components/ComparisonPanel.tsx   Backend comparison block, overall status (text + symbol), elapsed clock
  components/ClinicalContextPanel.tsx  Patient/procedure/vessel/lesion/stent creation forms (in the collapsed "Add patient" section)
  components/VesselCanvas.tsx      Canvas 2D vessel render from the real backend-derived geometry (patient + reference, shared scale)
  components/MetricsPanel.tsx      Inline-SVG charts: pressure drop, velocity at the narrowing, deviation (whole session, status-change markers), narrowing over time, absolute pressure, flow + metrics table
  components/AlertBanner.tsx       Dismissible live status-change alerts (role="alert"), icon + border pattern per level
  hooks/useSessionTrace.ts         Whole-session ratio/narrowing trace (bounded at 400 points by halving) + status changes
  components/MLPredictionPanel.tsx ML flow-state + confidence display (reads the WS stream's own prediction, never calls POST /ml/predict)
  components/StatusOverview.tsx    Backend health/model/dataset status strip
  components/DisclaimerBanner.tsx  Always-rendered non-clinical disclaimer
  components/core/*.tsx            Read-only clinical summary cards (PatientHeader, ProcedureSummary, VesselSummary, MonitoringSessionSummary, MonitoringStatus, EventTimeline)

config/scenarios/*.yaml      5 preset scenarios (healthy, mild, moderate, severe, stented) — validated at startup
scripts/generate_dataset.py  Phase-3 dataset-generation CLI (sampling -> simulate -> window -> split -> validate -> write)
scripts/train_baseline.py    Training-pipeline CLI (load -> select -> refit -> evaluate -> persist -> write experiment record)
scripts/seed_demo_patients.py  Five synthetic stented patients, Patient A-E; E has a simulated progression 0.90 -> 0.25 over 120 s, sigmoid (idempotent; renames old "Demo A-D" rows and updates an older Patient E's stent values in place; --reset removes only them)
data/                        Generated datasets (gitignored except .gitkeep; regenerable)
models/                      Trained model artifacts (gitignored except .gitkeep; regenerable)
experiments/                 COMMITTED reproducibility manifests (small JSON/SVG, never the model binary or dataset itself)
tests/                       Mirrors the source layout 1:1 (tests/{simulation,datasets,ml,backend,integration}/)
docs/                         architecture.md (canonical as-built), api.md, mathematical_model.md, ml_methodology.md,
                              simulation_methodology.md, limitations.md, STENTGUARD_ARCHITECTURE_DRAFT.md (historical, superseded)
```

## 4. Data flow

**Plain (non-clinical) simulation flow:**
```
Browser                FastAPI                           Simulator / ML
───────                ───────                           ──────────────
GET /scenarios   ───▶  scenario_registry (in-memory,      config/scenarios/*.yaml,
                       validated once at startup)         validated via ScenarioConfig

POST /simulation/start ─▶ SimulationSessionStore.start()
                          ├─▶ simulate()/simulate_after_stent()  [real, synchronous,
                          │   (simulation/stentguard_sim)         ~2ms, full trajectory
                          │                                       computed in one call]
                          └─▶ caches SimulationResult in-memory, returns {session_id, ws_url}

WS /simulation/{id}/stream ─▶ simulation_stream.stream_session()
                               streams at ~25 Hz, 1:1 sim:wall-clock, continuously: after the
                               first pass it repeats whole post-warm-up cardiac cycles until
                               stop/disconnect; ml_prediction via InferenceService.predict()
                               (frozen RandomForestClassifier, models/random_forest_v1/)
                               re-scored once per new feature window, in a worker thread;
                               a stent with a simulated progression streams its precomputed
                               per-heartbeat steps instead (progression.py), switching at the
                               flow minimum; every frame carries comparison.trend and, for a
                               progression, comparison.progression
                          ◀─ StreamFrame JSON (t, pressure, flow, geometry, vessel_geometry,
                             ml_prediction, ml_available, velocity, reference, comparison,
                             ml_window_index) pushed to the browser every tick

Browser renders:        useSimulationStream → useSimulation → SimulationPanel
                         → VesselCanvas (geometry) + MetricsPanel (history) + MLPredictionPanel
```

**Clinical (patient-linked) flow adds a SQLite round trip:**
```
POST /patients, /vessels, /vessels/{id}/lesions, /vessels/{id}/stents
   → *_repository.py → SQLite (data/core/stentguard_core.sqlite3)

POST /monitoring/sessions {vessel_id}       → monitoring_sessions row, status="created"
POST /monitoring/sessions/{id}/start
   → clinical_scenario.build_clinical_scenario_config(vessel_id, ...)
     (reads vessel + its latest lesion + latest DEPLOYED stent from SQLite,
      derives a real ScenarioConfig — same shape the preset YAML path produces)
   → SimulationSessionStore.start(scenario_config, monitoring_session_id=...)
   → monitoring_sessions.simulation_session_id is now populated; ws_url returned

While that WS stream runs AND monitoring_session_id is set:
   simulation_stream._record_monitoring_snapshot() throttles writes into
   measurements (≤1/simulated-second), predictions (only on class/confidence
   change), and events (a transition INTO "severe", or a change of the
   comparison status level) — all SQLite,
   all read back via GET /monitoring/sessions/{id}/{measurements,predictions,events}
```

Nothing is ever double-computed: the clinical tables store **pointers**
(`simulation_session_id`) into the in-memory `SimulationSessionStore`, never
a second copy of pressure/flow/geometry — see
`backend/app/schemas/monitoring.py`'s own docstring for this boundary.

## 5. API routes

All routes registered in `backend/app/main.py`. No authentication on any
route (deliberate MVP/Core scope, not an oversight — see §7).

| Method & Path | Purpose |
|---|---|
| `GET /health` | Liveness + `model_service_loaded` readiness flag (never triggers a model load) |
| `GET /scenarios` | List the 5 validated preset scenarios |
| `GET /scenarios/{scenario_id}` | Full config for one scenario (404 if unknown) |
| `POST /simulation/start` `{scenario_id}` | Runs the simulator synchronously, returns `{session_id, scenario_id, status, ws_url}` |
| `POST /simulation/{session_id}/stop` | Idempotent stop |
| `WS /simulation/{session_id}/stream` | Continuous stream (repeats whole cardiac cycles) with healthy reference + comparison per frame; client sends `{"action":"pause"\|"resume"\|"stop"}`; disconnect stops the session; closes 4404 (unknown) / 4409 (already stopped) |
| `GET /metrics/{session_id}` | Session-level pressure/flow/velocity/resistance summary, plus `reference` (the healthy reference's summary) |
| `POST /ml/predict` `{17 features}` | One-off inference against the frozen model (422 on validation failure, with `code` field) |
| `GET /ml/models` | Served model's manifest (version, hyperparameters, test metrics, feature schema) |
| `GET /datasets` | Metadata for the dataset the served model was trained on |
| `POST /patients` `{label, age_years?, sex?, notes?}` | Create a synthetic research-record patient |
| `GET /patients` | List all patients |
| `GET /patients/{patient_id}` | Retrieve one patient (404) |
| `POST /procedures` `{patient_id, procedure_type, performed_at, target_vessel, status?, notes?}` | Create (validates patient exists) |
| `GET /procedures/{procedure_id}` | Retrieve one (404) |
| `GET /patients/{patient_id}/procedures` | List for a patient |
| `GET /procedures/{procedure_id}/vessels` | List vessels recorded for a procedure |
| `POST /vessels` `{patient_id, procedure_id?, name, vessel_type?, baseline_radius_mm, baseline_length_mm}` | Create (validates patient/procedure ownership) |
| `GET /vessels/{vessel_id}` | Retrieve one (404) |
| `GET /vessels/{vessel_id}/state` | Vessel + its lesions + its stents in one response |
| `POST /vessels/{vessel_id}/lesions` `{location_frac?, severity_pct, length_mm}` | Add a lesion (422 if `length_mm` > vessel length) |
| `POST /vessels/{vessel_id}/stents` `{model_name?, location_frac?, deployment_state?, effectiveness?}` | Add a stent |
| `POST /monitoring/sessions` `{patient_id, procedure_id?, vessel_id? XOR scenario_id?, simulation_session_id?}` | Create (status `created`); `vessel_id`/`scenario_id` are mutually exclusive (422) |
| `GET /monitoring/sessions/{session_id}` | Retrieve one (404) |
| `GET /patients/{patient_id}/monitoring-sessions` | List for a patient |
| `GET /monitoring/sessions/by-simulation/{simulation_session_id}` | Reverse lookup: which patient/procedure owns this live simulation (404 if none; `simulation_session_live` can be honestly `false`) |
| `POST /monitoring/sessions/{session_id}/start` | `created`→`running`; derives + starts a real simulation from the linked vessel's clinical data (or scenario preset) if not already linked (404/409/422 on bad state) |
| `POST /monitoring/sessions/{session_id}/stop` | `running`→`stopped` (409 if not running) |
| `GET /monitoring/sessions/{session_id}/measurements` | All recorded measurements |
| `GET /monitoring/sessions/{session_id}/measurements/recent?limit=50` | Most recent N, chronological |
| `GET /monitoring/sessions/{session_id}/predictions` | Prediction history (each row carries the disclaimer) |
| `GET /monitoring/sessions/{session_id}/events` | Event history (`flow_state_severe` and `comparison_status_changed`) |
| `GET /monitoring/patient-overview` | Patient list for the dashboard: latest vessel, lesion, deployed stent, `monitorable` + reason |

Full request/response field documentation: `docs/api.md`.

## 6. Database schema

SQLite, `data/core/stentguard_core.sqlite3`, schema owned entirely by
`backend/app/core/db.py` (plain `CREATE TABLE IF NOT EXISTS` + one
`ALTER TABLE` migration guarded by `PRAGMA table_info` — no migration
framework).

| Table | Key columns | Notes |
|---|---|---|
| `patients` | `patient_id` (PK), `label`, `age_years`, `sex`, `notes`, timestamps | `label` is a free-text research identifier, never real PHI |
| `procedures` | `procedure_id` (PK), `patient_id` (FK), `procedure_type`, `performed_at`, `target_vessel`, `status`, `notes` | |
| `vessels` | `vessel_id` (PK), `patient_id` (FK), `procedure_id` (FK, nullable), `name`, `vessel_type`, `baseline_radius_mm`, `baseline_length_mm` | |
| `lesions` | `lesion_id` (PK), `vessel_id` (FK), `location_frac` (stored only — no spatial physics concept), `severity_pct`, `length_mm` | |
| `stents` | `stent_id` (PK), `vessel_id` (FK), `model_name`, `location_frac` (stored only), `deployment_state`, `effectiveness` | Only `deployment_state="deployed"` affects simulation |
| `monitoring_sessions` | `session_id` (PK), `patient_id`/`procedure_id`/`vessel_id` (FKs), `simulation_session_id` (pointer into the in-memory store, not a FK), `scenario_id`, `status`, `started_at`, `ended_at` | `vessel_id` column added by the one migration in `db.py` |
| `measurements` | `measurement_id` (PK), `session_id` (FK), `recorded_at`, `sim_time_s`, `pressure_mmhg`, `flow_ml_s`, `velocity_m_s`, `geometry_json` | Throttled to ≤1/simulated-second |
| `predictions` | `prediction_id` (PK), `session_id` (FK), `flow_state`, `confidence`, `model_version`, `disclaimer` | Written only when the classification actually changes |
| `events` | `event_id` (PK), `session_id` (FK), `event_type`, `severity`, `message`, `resolved` | Only `flow_state_severe` is ever written today |

Separately, **not in SQLite**: the in-memory `SimulationSessionStore`
(the real, currently-running simulation trajectories — lost on backend
restart, by design, per `docs/limitations.md`), and the frozen ML model
artifacts under `models/` (joblib + JSON manifest, gitignored/regenerable).

## 7. Environment variables

**Backend** (`.env.example`, prefix `STENTGUARD_`, read via `pydantic-settings`):
| Variable | Default | Used? |
|---|---|---|
| `STENTGUARD_CORS_ORIGINS` | `http://localhost:5173` | **Yes** — `backend/app/core/settings.py` |
| `STENTGUARD_LOG_LEVEL` | `INFO` | **Yes** — applied to the root logger once at startup (`logging.basicConfig`) in `main.py`'s `lifespan` |

`STENTGUARD_ENV`/`STENTGUARD_HOST`/`STENTGUARD_PORT` were removed from
`.env.example` — nothing ever read them.

**Frontend** (`frontend/.env.example`, copy to `.env.local`):
| Variable | Default | Used? |
|---|---|---|
| `VITE_API_BASE_URL` | `http://localhost:8000` | Yes — `frontend/src/api/client.ts::getApiBaseUrl()` |

No secrets anywhere (no auth in this MVP/Core scope — see §9).

## 8. Install, run, test

```bash
# Backend (from repo root)
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install fastapi "uvicorn[standard]" pydantic pydantic-settings pyyaml \
            numpy scipy scikit-learn joblib pyarrow \
            pytest pytest-asyncio httpx hypothesis
uvicorn backend.app.main:app --reload
# Must be run from repo root (pyproject.toml pins pythonpath = ["."])

# Frontend (from frontend/)
npm install
npm run dev        # Vite dev server at http://localhost:5173

# Tests
pytest                                 # backend + ml + simulation + datasets + integration (1692 passing as of 2026-10-13)
cd frontend && npm test                # vitest run (395 passing as of 2026-10-13)
cd frontend && npm run typecheck       # tsc -b
cd frontend && npm run build           # tsc -b && vite build
```

To regenerate the dataset/model from scratch:
```bash
python3 scripts/generate_dataset.py --size medium --seed 20260823 --write
python3 scripts/train_baseline.py
```

## 9. Incomplete, scope-limited, or noteworthy items

Everything below is either explicitly documented as a deliberate scope
boundary in `docs/limitations.md`/`docs/architecture.md`, or an observation
from reading the code directly — nothing here is guessed.

**Deliberate non-goals (not bugs):**
- No authentication/authorization on any route — explicit MVP/Core non-goal.
- No rate limiting anywhere.
- In-memory-only `SimulationSessionStore` — a backend restart silently loses
  every running simulation; `MonitoringSession.simulation_session_id` can
  then point at a session that no longer exists (`simulation_session_live`
  correctly reports `false` for this case rather than erroring).
- Not CFD: 0D lumped-parameter model, no spatial velocity/pressure field.
  `VesselState`'s dense 21-node mesh is real *geometry* (narrowing shape)
  but carries real pressure/velocity only at the two true endpoints —
  every interior node is explicitly `None`, never fabricated.
- Not a mechanical stent model: `apply_stent()` is one scalar substitution
  (`residual = pre_stent_pct * (1 - effectiveness)`), no strut geometry.
- `lesions.location_frac` / `stents.location_frac` are persisted clinical
  fields that the physics engine never reads (no spatial position concept
  exists in the solver) — stored for record-keeping only.
- Single train/val/test split, no cross-validation, test evaluated exactly
  once by architectural design (not a corner cut).
- `docs/STENTGUARD_ARCHITECTURE_DRAFT.md` is the original design-time
  proposal and disagrees with the as-built system in several places
  (e.g. its worked YAML example has `stenosis.location_frac` and
  `stent.recovery_factor`/`compliance_factor`, neither of which was ever
  implemented) — `docs/architecture.md` §16 documents every such gap
  explicitly and is the authoritative source where the two disagree.

**Local working-tree clutter — resolved** (as of the 2026-10-09 cleanup
pass): the cosmetic `frontend/package-lock.json` diff was reverted, the
stray root-level `package-lock.json` was deleted, and
`docs/presentation_visuals/*.svg` was committed. Local build artifacts
(`frontend/vite.config.{js,d.ts}`, `frontend/*.tsbuildinfo`,
`frontend/vite.log`, `frontend/vite_err.log`, `.pytest_phase4.log`,
`.vite_e2e_err.log`, `frontend/dist/`) were confirmed already covered by
existing `.gitignore` rules (`*.log`, `frontend/*.tsbuildinfo`,
`frontend/vite.config.js`, `frontend/vite.config.d.ts`, `frontend/dist/`)
— no new ignore rule was needed.

`pandas` and `scipy` were removed from `pyproject.toml` (confirmed, via
direct search, that neither is imported anywhere in the codebase).

**No literal `TODO`/`FIXME` markers exist anywhere in the source tree** —
checked directly via search across the repo.

## 10. Conventions

- **Singleton services**: every stateful backend service follows the
  identical pattern — module-level `_x_singleton`, `get_x()` (lazy-create,
  reuse), `reset_x()` (test-only, never called from production code).
  Examples: `get_inference_service`, `get_scenario_registry`,
  `get_session_store`, `get_connection`, `get_patient_repository`, etc.
- **Error handling**: domain errors are plain `ValueError`/`KeyError`
  subclasses (e.g. `PatientNotFoundError(KeyError)`,
  `ClinicalConfigurationError(ValueError)`) raised by services and caught
  in routers, translated to the appropriate HTTP status there — never a
  framework-level exception type leaking out of a service module. A single
  registered FastAPI exception handler (`InferenceRequestError` → 422) is
  the only app-wide handler; everything else is router-local `try/except`
  → `HTTPException`.
- **"Most specific check first"**: validation functions consistently check
  the more specific/diagnostic failure condition before the generic one
  (e.g. leakage-column vs. bookkeeping-column vs. generic "unknown feature"
  in `backend/app/schemas/inference.py`, repeated verbatim in
  `ml/stentguard_ml/evaluation/importance.py` and `calibration.py`).
- **"Read-only" test/production split**: almost every module that reuses
  an existing computation documents explicitly what it never does (never
  retrains, never re-splits, never recomputes) — a strong repo-wide
  convention of stating negative guarantees in docstrings, not just positive ones.
- **Directory ownership is enforced by convention, not tooling**:
  `simulation/` must contain no API/HTTP code and no backend imports;
  `backend/` must contain no physics equations (import, never reimplement);
  this is stated repeatedly in module docstrings and is a real, consistently
  honored boundary (verified: no HTTP/pydantic import anywhere under
  `simulation/`).
- **Non-clinical disclaimer propagation**: there is exactly one
  `NON_CLINICAL_DISCLAIMER` string constant
  (`backend/app/schemas/inference.py`), imported everywhere a disclaimer
  field is needed (`MLPredictResponse`, `MLPredictionFrame`,
  `PredictionResponse`) — never a second hand-copied string.
- **Frontend data-flow boundary**: every visualization/display component
  (`VesselCanvas`, `MetricsPanel`, `MLPredictionPanel`, the `core/*`
  summary cards) is purely presentational — props in, JSX out, zero
  `fetch`/`WebSocket` calls of its own. `security.test.ts` mechanically
  enforces part of this (e.g. the client never calls `POST /ml/predict`).
- **Frontend naming**: `camelCase` functions/variables, `PascalCase`
  components/types, one component per file, a co-located `*.test.tsx`
  next to almost every component/hook.
- **Python naming**: `snake_case` throughout; dataclasses are
  `frozen=True` by default unless genuinely mutable (e.g.
  `SimulationSession`, which tracks live status); every module begins
  with a substantial docstring explaining its architectural role, scope
  boundary, and what it deliberately does *not* do.
- **No ORM, no migration framework, no state-management library** — each
  explicitly chosen over an added dependency per repeated "simplest thing
  that can evolve cleanly" rationale in module docstrings.

---

## Summary

The codebase is unusually thorough in self-documentation: nearly every
module's docstring states not just what it does but what it deliberately
does *not* do, and `docs/architecture.md` §16–18 performs its own audit
against the original design draft, classifying every claim as
SUPPORTED/PARTIALLY SUPPORTED/NOT ESTABLISHED. I found no silent
inconsistency between the docs and the code during this read-through —
every doc claim I spot-checked against the actual module matched. The only
real "unfinished" items are working-tree housekeeping (§9's lockfile/
untracked-file list), not code defects.

## Resolved (2026-10-09 cleanup pass)

Per direction: `docs/presentation_visuals/*.svg` committed; `pandas` and
`scipy` removed from `pyproject.toml` (neither was imported anywhere);
`.env.example` trimmed to `STENTGUARD_CORS_ORIGINS` + `STENTGUARD_LOG_LEVEL`
(now actually wired into `logging.basicConfig` at startup), with
`STENTGUARD_ENV`/`HOST`/`PORT` removed; the in-memory
`SimulationSessionStore` restart-loss gap stays a permanent, documented
limitation (`docs/limitations.md`), not a planned fix.
