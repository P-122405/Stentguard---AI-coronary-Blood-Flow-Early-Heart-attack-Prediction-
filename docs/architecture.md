# StentGuard Architecture (As-Built)

> **Not a medical device.** See the root [`README.md`](../README.md) and
> [`docs/limitations.md`](limitations.md) for the full non-clinical
> disclaimer. This document describes what the repository actually
> implements today. Where it differs from
> [`docs/STENTGUARD_ARCHITECTURE_DRAFT.md`](STENTGUARD_ARCHITECTURE_DRAFT.md)
> (the original design-time proposal), this document is authoritative for
> current behavior; the draft is kept for historical design rationale and is
> explicitly marked "superseded" or "aspirational" wherever the two disagree
> (see §16).

## 1. System overview

StentGuard has five layers, all implemented and covered by automated tests:

| Layer | Package | Role |
|---|---|---|
| Simulation | `simulation/stentguard_sim/` | Pure physics: turns a scenario configuration into a pressure/flow/velocity trajectory. No HTTP, no ML, no I/O beyond nothing. |
| Dataset pipeline | `datasets/stentguard_datasets/` | Offline: turns simulation trajectories into windowed, labeled feature rows and a case-grouped train/val/test split. |
| ML | `ml/stentguard_ml/` | Offline: trains/selects/persists a classifier from the dataset pipeline's output. Online: a singleton service that loads the frozen model and serves predictions. |
| Backend | `backend/app/` | FastAPI app: orchestrates the three layers above behind REST + one WebSocket endpoint. Contains no physics or ML logic of its own — only orchestration. |
| Frontend | `frontend/src/` | React/TypeScript/Vite patient-first monitoring dashboard: patient list, live patient-vs-healthy-reference vessel views and charts, comparison panel, ML prediction display. Contains no physics or ML logic. |

A sixth, cross-cutting concern — **reproducibility** — is not a runtime layer
but a filesystem convention: `experiments/` holds committed,
pointer-plus-summary records of the dataset-generation and model-training
runs that produced the artifacts currently served (`models/`, `data/`, both
gitignored and regenerable).

Communication is REST for everything except the live simulation stream,
which is a single WebSocket endpoint. The backend is the only component that
talks to the simulation engine, the ML inference service, or the filesystem
artifacts — the frontend only ever talks to the backend.

## 2. Architecture diagram

Reflects only implemented components and the calls verified in code (§11
traces each edge to its source).

```mermaid
flowchart LR
    subgraph FE["Frontend (React/TS/Vite)"]
        Client["api/client.ts (REST)"]
        WSHook["useSimulationStream (WS)"]
    end

    subgraph BE["Backend (FastAPI, backend/app)"]
        RestRoutes["REST routers\n/health /scenarios /simulation /metrics /ml /datasets"]
        WSRoute["WS /simulation/{id}/stream"]
        Registry["ScenarioRegistry\n(singleton)"]
        SessionStore["SimulationSessionStore\n(singleton, in-memory)"]
        StreamSvc["simulation_stream\n(pacing, pause/resume, ML scoring)"]
        InferenceSvc["InferenceService\n(singleton)"]
        DatasetInfoSvc["dataset_info service"]
    end

    Solver["simulation.stentguard_sim.solver\n.run_simulation (one-shot, algebraic)"]
    FeatureExtract["datasets.stentguard_datasets.features\n.extract_features_from_result"]
    LoadModel["ml.stentguard_ml.persistence.load_model"]

    ConfigYAML[("config/scenarios/*.yaml")]
    ModelArtifact[("models/random_forest_v1/\n{model.joblib, manifest.json}")]
    ExpRecords[("experiments/exp_.../\nmanifest.json, metrics.json, plots/")]
    DataArtifact[("data/processed/.../\nfeatures.parquet, metadata.json")]

    Client -- "REST" --> RestRoutes
    WSHook -- "WebSocket" --> WSRoute

    RestRoutes -- "GET /scenarios*" --> Registry
    Registry -- "loads at startup" --> ConfigYAML

    RestRoutes -- "POST /simulation/start" --> SessionStore
    SessionStore -- "runs once, caches result" --> Solver

    RestRoutes -- "POST /simulation/{id}/stop" --> SessionStore
    RestRoutes -- "GET /metrics/{id}" --> SessionStore

    WSRoute --> StreamSvc
    StreamSvc -- "reads cached trajectory" --> SessionStore
    StreamSvc -- "windows trajectory once" --> FeatureExtract
    StreamSvc -- "scores latest window" --> InferenceSvc

    RestRoutes -- "POST /ml/predict, GET /ml/models" --> InferenceSvc
    InferenceSvc -- "loads once" --> LoadModel
    LoadModel -- "reads + validates" --> ModelArtifact
    LoadModel -.->|"dataset_provenance points to"| DataArtifact

    RestRoutes -- "GET /datasets" --> DatasetInfoSvc
    DatasetInfoSvc -- "reads" --> ExpRecords
```

## 3. Repository structure

| Directory | Responsibility | Notes |
|---|---|---|
| `simulation/` | Physics only — geometry, resistance, waveform, stent-effect, solver, results, unit conversions, validation predicates. Never imports `backend/`, `ml/`, or `datasets/`. | Protected path (see `docs/limitations.md`) |
| `datasets/` | Dataset column schema, warm-up/windowing, feature extraction, case-grouped splitting, sampling, validation. Imports `simulation/` as a library; never reimplements physics. | Not present in the architecture draft's original Section 31 table — added as its own top-level package rather than nested under `data/`, since it holds *code* (schema/pipeline logic), not generated data |
| `ml/` | Feature loading/joining, training (3 baselines), model selection, persistence, inference-service logic, evaluation (metrics/importance/calibration/plots), experiment records. Imports `simulation/` and `datasets/` as libraries. | |
| `backend/` | FastAPI orchestration only: routers, Pydantic schemas, thin services. Never reimplements physics or model-fitting logic — always imports `simulation/`/`ml/`/`datasets/`. | |
| `frontend/` | Presentation and user input only. No physics or ML computation. | |
| `config/` | Declarative YAML scenario definitions — data, not code. | Protected path |
| `models/` | Serialized trained-model artifact + manifest (`random_forest_v1/`). | Gitignored, regenerable via `scripts/train_baseline.py` |
| `data/` | Generated/processed synthetic datasets (raw + windowed feature Parquet, metadata JSON). | Gitignored, regenerable via `scripts/generate_dataset.py` |
| `experiments/` | Committed, hash-pinned reproducibility records — pointers + summaries, never a duplicate of the dataset/model binaries. | |
| `scripts/` | Two CLIs: `generate_dataset.py`, `train_baseline.py`. Thin orchestrators over `ml`/`datasets` library code. | |
| `tests/` | Unit (`simulation/`, `datasets/`, `ml/`), backend contract (`backend/`), and cross-cutting integration tests (`integration/`). Frontend tests live alongside their source in `frontend/src/`. | |
| `docs/` | This document plus the methodology/reference documents linked throughout. | |

## 4. Frontend architecture

Plain React function components and hooks — no state-management library
(Zustand, listed in the architecture draft's Section 33/34 as an intended
technology, was never installed; see §16). No chart library either
(`MetricsPanel`'s time-series charts are hand-rolled inline SVG).

- **`api/client.ts`** — a small typed wrapper over `fetch`, one function per
  REST endpoint (all nine except `POST /ml/predict` — see §6), returning a
  uniform `ApiResult<T> = { ok, data } | { ok: false, error }` so every
  caller handles network/HTTP/parse failures the same way.
- **`api/types.ts`** — TypeScript interfaces mirrored field-for-field from
  the backend's Pydantic schemas (kept manually in sync; there is no shared
  schema-generation step).
- **`api/wsUrl.ts`** — resolves the relative `ws_url` a session-start
  response returns into an absolute `ws://`/`wss://` URL against the same
  base URL the REST client uses.
- **`hooks/useSimulationStream`** — the WebSocket connection/message hook.
- **`hooks/useSimulation`** — composes the stream hook with the REST stop
  call into one session state machine that attaches to sessions started
  server-side (`startExisting`; the preset-scenario start path the removed
  dropdown used is gone); this is the "small local
  store" the architecture draft's Section 27 describes, implemented as a
  plain hook rather than a global store.
- **`hooks/useMetricsHistory`** — accumulates the live `StreamFrame` history
  for charting and fetches `GET /metrics/{session_id}` once per session.
- **Components** — `SimulationPanel` (owns `useSimulation()`, the shared
  session state every child reads; two views — the patient list, and the
  per-patient analysis view a card click opens, which starts monitoring and
  shows the stented patient and the healthy reference side by side), `PatientList`
  (one card per patient with the backend's physics status badge),
  `VesselCanvas` (Canvas 2D rendering of the lumped geometry, annotated with
  the backend's minimum lumen diameter and, for the patient, the percentage
  narrowing), `ComparisonPanel` (large status badge with a plain-language
  sentence; patient / reference / difference for narrowing, lumen area, peak
  pressure drop, peak velocity at the narrowing and resistance; "Physics
  comparison" and "ML classifier" as two separate results with a neutral
  note when the backend reports they disagree, plus Trend and progression
  rows), `AlertBanner` (one dismissible, screen-reader-announced banner per
  status change seen, at the top of the monitor), `MetricsPanel` (SVG charts
  in the order that separates patient from reference -- pressure drop
  across the vessel and velocity at the narrowest section, patient solid vs
  reference dashed on zero-based axes; the pressure-drop ratio on a
  labelled log axis with the two thresholds and three status bands, over
  the whole session with a labelled line at each status change;
  narrowing over time, also whole-session (both from `useSessionTrace`,
  bounded at 400 points by halving);
  absolute pressure with a marked axis break; flow as one line, since it is
  the same input for both -- each with axis titles and units, a legend and
  current readouts; and a patient / healthy reference / difference
  session-metrics table),
  `MLPredictionPanel` (displays
  `latestFrame.ml_prediction` — it never calls `POST /ml/predict` itself,
  see §6), `DisclaimerBanner` (always rendered, independent of state),
  `StatusOverview` (health/model/dataset check).

**Ward view** (`components/ward/WardView.tsx`, `WardTile.tsx`) is the second
top-level view, opened from the header. It reads `WS /ward/stream` through
`hooks/useWardStream.ts` and renders the backend's snapshot: a full-width
alarm bar, then one tile per patient sorted by alarm severity and
unacknowledged-first. The alarm rules and the alarm states are decided by the
backend (`services/ward.py`); the view plays sounds for alarm ids it has not
seen (`alarms/alarmSound.ts`, Web Audio, no audio files), announces new alarms
through an assertive live region, and flashes the tab title while any alarm
is unacknowledged. The pure rules (tile order, what is new, silence timing)
are in `alarms/alarmRules.ts`. Both views stay mounted and only one is shown,
so the ward stream stays open while a single patient is on screen. A tile
opens that patient's analysis attached to the ward's running session through
`SimulationPanel`'s `attachRequest`, which uses `useSimulation().detach()`
rather than stop, so the ward keeps monitoring.

Errors surface via the `ApiResult`/`ApiError` shape from `api/client.ts`;
there is no global error boundary or toast/notification system.

## 5. Backend architecture

FastAPI application (`backend/app/main.py`) composed of the MVP simulation/ML
routers plus the Core Phase 1/2 clinical/monitoring routers, each a thin
wrapper over one or two services:

| Router | Prefix | Depends on |
|---|---|---|
| `health` | `/health` | `inference.is_inference_service_loaded` (a pure peek, never triggers a load) |
| `scenarios` | `/scenarios` | `scenario_registry.get_scenario_registry` |
| `simulation` | `/simulation` | `scenario_registry`, `simulation_session.get_session_store`, `simulation_stream.stream_session` |
| `metrics` | `/metrics` | `simulation_session.get_session_store` |
| `ml` | `/ml` | `inference.get_inference_service` |
| `datasets` (untagged prefix) | `/datasets` | `inference.get_inference_service`, `dataset_info.read_served_dataset_record` |
| `patients` | `/patients` | `patient_repository.get_patient_repository` |
| `procedures` (untagged prefix) | `/procedures`, `/patients/{id}/procedures` | `procedure_repository`, `patient_repository` |
| `vessels` (untagged prefix) | `/vessels`, `/procedures/{id}/vessels` | `vessel_repository`, `patient_repository`, `procedure_repository` |
| `monitoring` (untagged prefix) | `/monitoring/sessions/...`, `/patients/{id}/monitoring-sessions` | `monitoring_repository`, `patient_repository`, `procedure_repository`, `scenario_registry`, `simulation_session.get_session_store` |

The last four are the Core clinical/monitoring layer (`docs/api.md`'s "Core
clinical/monitoring endpoints" — full endpoint list there): a persisted
(SQLite, `backend/app/core/db.py`) patient/procedure/vessel/monitoring-session
domain, purely additive — no MVP router's path or behavior changes because
this layer exists. `monitoring`'s `start_monitoring_session` is the seam
that reaches into `simulation_session`/`scenario_registry` to start and link
a real MVP simulation session, via either of two mutually-exclusive paths: a
`scenario_id`-bearing session runs one of the five fixed preset scenarios
unchanged; a `vessel_id`-bearing session (Core Phase 2I,
`backend.app.services.clinical_scenario.build_clinical_scenario_config`)
instead derives a patient-specific `ScenarioConfig` from that vessel's own
recorded lesion/stent rows — see §8a. `vessels`'s `create_lesion` route also
calls into `clinical_scenario.validate_lesion_length` (the same length check
`build_clinical_scenario_config` re-applies defensively at start time) so a
lesion longer than its own vessel is rejected at record-creation time, not
deferred to a later, harder-to-diagnose simulation-start failure. Every
other Core route only ever touches SQLite.

**Startup (`lifespan`)**: eagerly loads and validates the scenario registry,
and opens/schema-inits the SQLite connection, so a malformed
`config/scenarios/*.yaml` file or a filesystem/schema problem both fail app
startup visibly. The ML model is deliberately *not* loaded at startup — it
loads lazily on first `/ml/*` or `/datasets` request (or the first WS stream
connection — see §7), which is exactly what `GET /health`'s
`model_service_loaded` flag reports.

**Services** (`backend/app/services/`) are the only place outside
`simulation/`/`ml/`/`datasets/` that touch those packages, and every one
follows the same singleton pattern — `get_x()` lazily creates and caches a
process-wide instance, `reset_x_cache()` is a test-only hook:

- `scenario_registry` — loads/validates YAML once.
- `simulation_session` — runs the real simulator synchronously and caches
  the result in an in-memory `dict[session_id, SimulationSession]`.
- `simulation_stream` — replays a cached trajectory over WebSocket (§7).
- `inference` — loads the frozen model once via `ml.stentguard_ml.persistence`.
- `dataset_info` — reads the dataset-generation experiment record the
  currently-served model's manifest points to.

**Settings** (`backend/app/core/settings.py`) expose two consumed fields:
`cors_origins` (from `STENTGUARD_CORS_ORIGINS`, default
`http://localhost:5173`) and `log_level` (from `STENTGUARD_LOG_LEVEL`,
default `INFO`, applied to the root logger once via `logging.basicConfig`
in `main.py`'s `lifespan`). `STENTGUARD_ENV`/`HOST`/`PORT` were removed from
`.env.example` — nothing ever read them.

**Ward service** (`services/ward.py`, routes in `api/ward.py`): `WardMonitor`
starts one single-patient monitoring session per monitorable patient, through
the same start path the Patients view uses, and marks those sessions
`ward_owned` so no single viewer can stop them. A 0.25 s tick reads each
patient's latest runner frame, feeds the pure `AlarmEngine` (warning on
`deviating`, critical on `significantly deviating`, with the escalation and
clearing rules in `tests/backend/test_ward.py`), keeps a 60 s pressure-drop
history per patient, and builds the snapshot the stream sends. Alarm events are
written to the existing events table. The tick stops the ward after 60 s with
no viewer.

**Error handling**: a single registered exception handler maps
`InferenceRequestError` (raised only by `POST /ml/predict`'s validation) to
HTTP 422 with a stable `{code, message}` body; every other error path uses
FastAPI's default `HTTPException` → `{"detail": "..."}`. Neither path ever
leaks a stack trace or filesystem path.

## 6. API and WebSocket boundaries

Full field-level contract: [`docs/api.md`](api.md). This section covers the
boundary shape only.

- **REST** governs everything except the live stream: scenario discovery,
  session start/stop, point-in-time metrics, ML prediction on an
  explicit feature window, and read-only model/dataset metadata.
- **WebSocket** (`WS /simulation/{session_id}/stream`) is the sole live-data
  channel. A client first creates a session via `POST /simulation/start`
  (REST), then connects to the `ws_url` that response returns.
- **Stream lifecycle**: connect → optionally receive `pause`/`resume`/`stop`
  control messages → receive `StreamFrame` pushes on a fixed 40 ms
  schedule (25 Hz; a frame that would repeat the previous sample is
  skipped), with `t` paced 1:1 with wall-clock time, continuously (§12) → the stream ends when a `stop` is issued (via either
  the WS control message or the REST stop endpoint) or the client
  disconnects, which also stops the session. Close codes `4404` (unknown
  session) and `4409` (already stopped) are the only non-default codes in
  use.
- **REST/WS relationship**: `SessionStatus` (`running`/`stopped`) is REST-
  visible and shared — stopping via either surface converges on the same
  idempotent `SimulationSessionStore.stop()`. Pause/resume, by contrast, is
  WebSocket-runtime-only state (`_ConnectionState`, keyed by session id) and
  never appears in any REST response — pausing a stream does not change a
  session's REST-visible status.

## 7. Simulation architecture

Full equations: [`docs/mathematical_model.md`](mathematical_model.md).
Engineering/session-level detail: [`docs/simulation_methodology.md`](simulation_methodology.md).
Summary for architectural purposes:

`simulation.stentguard_sim.solver.run_simulation` is a **synchronous,
one-shot, purely algebraic** function — no ODE, no adaptive stepping, no
incremental state. Given a validated `ScenarioParams`, it evaluates a fixed
time grid in a single pass and returns the complete `SimulationResult`
(pressure, flow, velocity, pressure-drop time series plus summary metrics)
immediately. This is why the backend's "start a session" operation (§5, §12)
runs the whole simulation up front rather than advancing it incrementally —
there is nothing to advance incrementally.

The model is a single lumped vessel segment (proximal→stenosis→distal, no
branching), with a stenosis modeled as additional Hagen–Poiseuille
resistance and a stent modeled as a parameter substitution on the residual
stenosis percentage — never a separate code path or mechanical simulation.

**Not implemented, despite appearing in the architecture draft's Section 11
example**: `geometry.nodes` (a spatial node mesh) and a stenosis
position-along-vessel value as a *physics* quantity. The physics engine
itself has no spatial discretization within a segment at all —
`GeometrySummary` in a `StreamFrame` reports lumped scalars (baseline/
effective radius, vessel/stenosis length), never node coordinates. See
§16.A.

**Added later, and distinct from the above (Core Phase 2F)**:
`StreamFrame.vessel_geometry` *does* carry a 21-point spatial boundary-curve
payload (`VesselGeometryPayload`) for rendering — see §7a. This is not a
contradiction of the paragraph above: `vessel_geometry` is a derived,
purely-geometric visualization construct computed once per session from the
same lumped scalars, never a second physics computation, and it carries real
per-point pressure/velocity values at exactly its two true endpoints only
(everything interior is shape, not simulated signal). §7a and §9a below give
the full, honest breakdown of which rendered pixels are physics output.

### 7a. Vessel geometry / visualization pipeline (Core Phase 2F)

```
VesselState (3 nodes: proximal/throat/distal — the model's real physics points)
        │  simulation.stentguard_sim.vessel_state.vessel_state_from_result
        ▼
dense VesselState (21 nodes, DEFAULT_DENSE_NODE_COUNT — odd, so a centered
        │  lesion's own s_frac == 0.5 always lands on a sampled node)
        │  simulation.stentguard_sim.dense_vessel_state.dense_vessel_state_from_result
        ▼
radius/stenosis taper profile (smooth raised-cosine, zero value/derivative at
        │  both lesion edges, minimum at the lesion's arithmetic center)
        │  simulation.stentguard_sim.stenosis_profile.stenosis_radius_profile
        ▼
centerline + upper/lower boundary curves (2D layout space, millimetres —
        │  explicitly not screen pixels; centerline includes an arbitrary,
        │  documented "gentle organic undulation" with no physiological
        │  meaning)
        │  simulation.stentguard_sim.vessel_geometry.build_vessel_geometry
        ▼
VesselGeometryPayload (list of {s_frac, upper_x_mm, upper_y_mm,
        │  lower_x_mm, lower_y_mm} + stenosis interval + stent presence)
        │  backend.app.services.vessel_geometry_payload.build_vessel_geometry_payload
        │  — computed exactly ONCE per WS connection (shape never varies
        │  across a trajectory in this model), then reused on every frame
        ▼
StreamFrame.vessel_geometry  →  frontend/src/components/VesselCanvas.tsx
```

**The honesty boundary, per-node** (`dense_vessel_state.py`'s own
docstring, verified against the actual endpoint-selection code): a node's
`s_frac`/`x_mm`/`y_mm`/`radius_mm` is real geometry (narrowed by the real
recorded/preset `severity_pct`) at every one of the 21 samples — but
`pressure_mmhg`/`velocity_m_s` are non-`None` **only at the two true
endpoints** (`s_frac == 0.0` and `1.0`); all 19 interior nodes carry
`pressure_mmhg=None, velocity_m_s=None` by construction, never an
interpolated or fabricated value. `flow_ml_s` is the one exception carried
at every node, because flow is conserved along this single non-branching
segment at every instant (a real, already-computed 0D scalar, simply
restated per node, not re-derived per node).

**What `VesselCanvas.tsx` actually draws**: a closed lumen/wall shape from
the two boundary curves (`drawLumenAndWall`, a filled+stroked path — not two
parallel lines), a shaded stenosis-interval highlight over the same
geometry payload (never a separately-fabricated shape), plain text labels
for the two real endpoint pressure values and the real flow value, and a
small ML-flow-state status dot kept deliberately separate (chromatically and
spatially) from the stenosis highlight so it cannot be read as having
determined the lesion's shape/location/severity. **No spatial stent
rendering exists** — `StentRegion.s_start_frac`/`s_end_frac` are always
`None` (no real stent location data anywhere in the system), so stent
presence is shown only as a plain, non-spatial "present/not present" badge.
The canvas's own caption states this explicitly: "Schematic educational
visualization — not an anatomically accurate rendering, and not a
diagnostic tool."

## 8. Scenario/config architecture

```
config/scenarios/*.yaml  →  ScenarioRegistry (loads + validates once, at startup)
                          →  backend.app.schemas.scenario.ScenarioConfig  (pydantic, extra="forbid")
                          →  backend.app.services.simulation_session._run_scenario
                          →  simulation.stentguard_sim.parameters.ScenarioParams
                          →  run_simulation(...)
```

Five preset scenarios ship today (`healthy`, `mild`, `moderate`, `severe`,
`stented`), each a YAML file whose own `id:` field — not its filename — is
the registry key. A malformed file raises `ScenarioRegistryError` at load
time (startup, or lazily on first access in tests).

**Accepted vs. actually used**: `ScenarioConfig` accepts `vessel`
(`radius_mm`, `length_mm`), `stenosis` (`severity_pct`, `length_mm`), `stent`
(`present`, `effectiveness`), `heart_rate_bpm`, `duration_s`, and `tags` —
every one of these is used, unmodified, by `_run_scenario`. Any
`ScenarioParams` field *not* covered by `ScenarioConfig` (`mean_flow_ml_s`,
`waveform_amplitude`, `timestep_s`, `blood_viscosity_pa_s`,
`reference_pressure_mmhg`) silently takes `ScenarioParams`'s own default —
there is no way to override these via a scenario YAML file today. The
architecture draft's `stenosis.location_frac` and
`stent.recovery_factor`/`compliance_factor` fields are not part of the
schema at all (§16.B) — they are omitted, not accepted-but-ignored.

### 8a. Clinical scenario builder (Core Phase 2I)

A second, parallel producer of `ScenarioConfig` exists alongside the YAML
registry above — `backend.app.services.clinical_scenario
.build_clinical_scenario_config`, the sole translation point from persisted
clinical records to the same schema:

```
Patient  →  Procedure  →  Vessel (vessels table: baseline_radius_mm,
                            baseline_length_mm)
                              │
                              ├─ Lesion(s) (lesions table)
                              └─ Stent(s)  (stents table)
                              │
                              ▼  build_clinical_scenario_config
                    backend.app.services.clinical_scenario
                              │
                              ▼
                       ScenarioConfig  (identical schema/shape to the
                              │         YAML-registry path — §8)
                              ▼
        SimulationSessionStore.start(config, monitoring_session_id=...)
              (the same store/method the preset path uses — no second
               simulation engine, no bypass)
```

Field-level mapping and selection rules (each independently covered by
`tests/backend/test_clinical_scenario.py` and end-to-end by
`tests/integration/test_clinical_simulation_integration.py`):

| Clinical source | `ScenarioConfig` field | Rule |
|---|---|---|
| `vessels.baseline_radius_mm` | `vessel.radius_mm` | Direct |
| `vessels.baseline_length_mm` | `vessel.length_mm` | Direct |
| Most recently created lesion (`created_at`, `rowid`-tiebroken) | `stenosis.severity_pct`, `stenosis.length_mm` | Selection, never aggregation; no lesion → `severity_pct=0.0` (honest healthy baseline, never a fabricated row) |
| Most recently created **deployed** stent (`deployment_state == "deployed"`, others filtered out first) | `stent.present`, `stent.effectiveness` | No deployed stent → `stent.present=False`; deployed with `effectiveness IS NULL` → falls back to `physics.stent.DEFAULT_STENT_EFFECTIVENESS` (0.85), reported as source `"fallback"` vs. `"clinical"` |
| `lesions.location_frac`, `stents.location_frac` | *(none)* | Never read — no position-along-vessel concept exists anywhere in the physics engine (§7) |

Validation: `vessel_id`/`scenario_id` are mutually exclusive on
`MonitoringSessionCreateRequest` (a request with both is rejected, HTTP 422,
by a Pydantic model validator — never resolved by an undocumented
precedence rule); vessel ownership (`vessel.patient_id`/`procedure_id`
matching the request) is checked both at `MonitoringSession` create time and
again, defensively, at start time; a lesion longer than its own vessel is
rejected at record-creation time (`POST /vessels/{id}/lesions`) and would be
rejected again at start time if one somehow existed regardless. See
`docs/limitations.md`'s "Core clinical/monitoring layer limitations" for the
full behavioral catalog and `docs/api.md` for the request/response contract.

## 9. ML architecture

Full methodology and actual results: [`docs/ml_methodology.md`](ml_methodology.md).
Architectural shape:

```
data/processed/.../{features.parquet, metadata.json}   (Phase 3 dataset artifacts)
        │  ml.stentguard_ml.features.loader.load_ml_dataset
        ▼
LoadedMLDataset (train/val/test, 17 canonical features)
        │  ml.stentguard_ml.training.model_selection.select_best_candidate
        │  (trains 3 candidates on train, scores on val, picks by macro-F1)
        ▼
refit_winner_on_train_and_val → evaluate_refit_winner_on_test (once)
        │  ml.stentguard_ml.persistence.save_model
        ▼
models/random_forest_v1/{model.joblib, manifest.json}
        │  ml.stentguard_ml.persistence.load_model (re-validates on every load)
        ▼
backend.app.services.inference.InferenceService  (process-wide singleton)
        │  .predict()  →  .predict_proba() only, never .fit()
        ▼
POST /ml/predict  /  WS ml_prediction  /  GET /ml/models
```

`ml.stentguard_ml.experiment_record.write_experiment_record` reads back the
already-persisted model manifest (never retrains) to write the Section 30
reproducibility record; `write_experiment_plots` separately renders the
feature-importance/calibration SVGs (§10 covers what is and isn't in the
committed record). The inference singleton is loaded exactly once per
backend process and never refit — training and serving are fully disjoint
code paths that only meet at the filesystem (`models/`).

## 10. Evaluation and experiment architecture

Two committed experiment records under `experiments/`, both pointer-plus-
summary (never duplicating the gitignored dataset/model binaries — only
their SHA-256 hashes):

| Record | Kind | Key contents |
|---|---|---|
| `exp_0.1.0_medium_seed20260823/` | Dataset generation | Run counts, severity distribution, split case counts, artifact paths |
| `exp_0.1.0_random_forest_v1/` | Model training | Selection/refit/test metrics, `dataset_experiment_ref` (path + hash to the record above), `model_artifact_ref` (path + hash to the model binary + its manifest), software versions, `plots/` |

**Implementation capability and canonical artifact contents now agree
(RESOLVED, Phase 10 Step 3).** `ml.stentguard_ml.evaluation.importance`/
`calibration` are fully implemented and unit-tested; `write_experiment_plots`
has rendered their output as SVG (`plots/feature_importance.svg`,
`plots/calibration.svg`, both committed). Through Phase 9, the committed
`exp_0.1.0_random_forest_v1/metrics.json` — the canonical frozen record —
contained only `selection_metric`, `tie_break_metric`, `selected_candidate`,
`candidates_val_metrics`, `final_test_metrics`, and `split_counts`, predating
the `experiment_record.py` capability that also persists
`feature_importance`/`calibration` there. Phase 10 Step 3 closed this by
calling the existing, unmodified `write_experiment_record` against the
frozen model and validation split — `metrics.json` now contains both
sections, verified byte-for-value identical to an independent
recomputation and to the values already rendered in the two committed SVGs.
The six pre-existing fields are byte-for-value unchanged. See §16.D.

## 11. Data-flow narrative

**Startup**: FastAPI `lifespan` loads and validates `config/scenarios/*.yaml`
into the scenario-registry singleton. The ML model is *not* loaded yet.

**Simulation (standalone preset)**: `POST /simulation/start {scenario_id}` →
registry lookup → `simulation_session._run_scenario` calls
`simulate`/`simulate_after_stent` → `run_simulation` computes the complete
trajectory synchronously → a new `SimulationSession` is cached in
`SimulationSessionStore` → the response returns `session_id` + a relative
`ws_url`. The frontend then opens `WS /simulation/{session_id}/stream`,
which replays the cached trajectory (§7, §12).

**Simulation (patient-specific clinical)**: `POST /monitoring/sessions
{patient_id, procedure_id?, vessel_id}` persists a `MonitoringSession` row
(status `created`, no simulation yet) → `POST /monitoring/sessions/{id}
/start` calls `clinical_scenario.build_clinical_scenario_config` (§8a) to
derive a `ScenarioConfig` from that vessel's current lesion/stent rows,
re-validated fresh at start time (never cached from create time, so a
lesion/stent added between create and start is picked up) → the exact same
`SimulationSessionStore.start()` used above runs it, this time also
recording `monitoring_session_id` on the `SimulationSession` → the response
carries the same `simulation_session_id`/`ws_url` shape, and the frontend
attaches to it via the same WS stream/replay machinery (§7, §12) with no
code path difference from that point on. Vessel geometry, ML inference, and
persisted measurements/predictions/events (§6) all behave identically for a
clinically-derived session as for a preset one.

**Healthy reference (monitoring redesign)**: `SimulationSessionStore.start()`
also runs `healthy_reference.healthy_reference_config(config)` — the same
`ScenarioConfig` with 0% stenosis and no stent — through the same
`_run_scenario` path, and caches it as `SimulationSession.reference_result`
on the same time grid. Each frame's `reference` block is a straight field
copy of that result at the patient's index, and its `comparison` block is
arithmetic over the two (`comparison.py`: differences, percentages, the
pressure-drop ratio and the threshold status, the velocity difference and
ratio at the narrowest section, and whether the ML class falls in the same
band as the status). `comparison.summary` (`build_comparison_summary`) is
built once per connection from the two cached results' own outputs --
`scenario.stenosis_percentage`, `parameters.effective_radius_m` /
`effective_area_m2` / `resistance_total_pa_s_m3`, and the maxima of
`pressure_drop.total` and `velocity.stenosis` -- as patient / reference /
difference / ratio, plus the two thresholds. `GET
/monitoring/patient-overview` runs the same patient and reference
configurations through `_run_scenario` to report each patient's
`comparison_status` before monitoring starts. No physics runs in
`backend/`.

**Simulated progression (time-compressed, synthetic)**: a stent row may
carry `progression_final_effectiveness`, `progression_duration_s` and
`progression_shape` (nullable columns added through the same
`PRAGMA table_info`-guarded `ALTER TABLE` pattern as
`monitoring_sessions.vessel_id`). `clinical_scenario` turns them into a
`ProgressionSpec` on the `ClinicalScenarioResult`;
`start_monitoring_session` passes it to `SimulationSessionStore.start()`,
which precomputes a `ProgressionPlan` (`progression.py`): step 0 is the
ordinary run, then one step per heartbeat, each `config` with only the
stent effectiveness changed, run through `_run_scenario` →
`simulate_after_stent()`, at most 1 percentage point of narrowing apart.
`simulation_stream` maps stream time to (step, sample) with
`progression_sample` — steps switch at the beat boundary taken at the
flow minimum of the simulated waveform; the last step is held — and builds
each frame from a per-step view (that step's run + the session's constant
reference + its effectiveness); the step's geometry payload and comparison
summary are built on first use and cached. The ratio history of the last
10 s gives `comparison.trend` (`compute_trend`); `_record_monitoring_snapshot`
writes `trend_warning` events from it. ML windows keep the plain session's
cadence and score the step active at each window's end, in the worker
thread. Plain sessions take the unchanged code path.

**ML**: `simulation_stream` reuses
`datasets.stentguard_datasets.features.extract_features_from_result`
(computed once per session, over the whole cached trajectory) to find the
feature window for the current stream time (`ml_window_position`: within
the cached trajectory, the most recently completed window; beyond it, the
window index keeps counting one per cardiac cycle and maps onto an
equivalent cached window), and scores it against the `InferenceService`
singleton (the same singleton `POST /ml/predict` uses) once per new window
— not on every tick — in a worker thread (`asyncio.to_thread`), so the
~130–220 ms scoring call never pauses frame delivery; frames carry the
previous prediction, with its own `ml_window_index`, until the new one is
ready. `ml_prediction` is `null` until the first complete
post-warmup window exists.

**Metrics**: `GET /metrics/{session_id}` reads
`SimulationSession.result.summary_metrics` (already computed at session
start) — it never reruns the simulation or recomputes anything. Its
`reference` field reads `SimulationSession.reference_result.summary_metrics`
the same way, so the healthy reference's summary costs no extra simulation.

**Evaluation** (offline, `scripts/`): `generate_dataset.py` samples scenario
parameters, runs the real simulator per sample, windows/extracts features,
splits by case, validates, and writes `data/generated/`, `data/processed/`,
and the dataset experiment record. `train_baseline.py` loads that dataset,
runs the training pipeline (§9), persists the model, and writes the
model-training experiment record (§10). Neither script runs as part of
serving a request — they are explicit, manually-invoked CLIs.

Every edge above is traceable to a specific function call verified by
reading the corresponding source file; none is inferred from the
architecture draft alone.

## 12. Lifecycle and concurrency model

- **Session creation**: one `SimulationSession` per `POST /simulation/start`
  call, keyed by a fresh UUID. Sessions are never reused or mutated in place
  beyond their `status`/`stopped_at` fields.
- **Isolation**: each session's cached trajectory and each WebSocket
  connection's `_ConnectionState` (pause flag, connected flag, cleanup task)
  are independent — no state is shared across sessions.
- **Pause/resume**: WebSocket-runtime-only (§6); tracked via an
  `asyncio.Event` plus an accumulated paused-duration offset so resuming
  never jumps the trajectory forward.
- **Continuous streaming (monitoring redesign)**: the stream does not end
  with the cached trajectory. `compute_loop_segment` finds the largest
  whole number of cardiac cycles after Phase 3's 2-cycle warm-up (75 bpm,
  10 s: `[1.6 s, 9.6 s)`, 10 cycles), and `stream_position` folds stream
  time back into that segment once the first pass is over, reporting
  `t = time[idx] + loops * loop_length` so `t` never decreases. Every
  simulated quantity is a function of the periodic flow waveform, so the
  sample after a wrap is the periodic continuation of the one before it —
  no jump. Only a trajectory shorter than one cardiac cycle (no segment)
  still ends on its own. Nothing under `simulation/` changed for this.
- **Explicit stop**: idempotent from either surface (REST or the WS `stop`
  control message) — stopping an already-stopped session is a no-op that
  returns current state, never an error.
- **Disconnect**: a client disconnect stops the session immediately, and,
  for a monitoring-linked session, its `MonitoringSession` too
  (`_stop_after_disconnect`) — a continuous session would otherwise stay
  `running` with nobody watching. A reconnect afterwards receives `4409`.
  (The older `DISCONNECT_TIMEOUT_S` cleanup task still exists as a backstop
  but is now a no-op for a session that was already stopped.) A stop issued
  externally while a tick is in flight is noticed on the *next* tick (bounded
  by the ~40 ms emit interval) — a same-connection `stop` message has no
  such delay.
- **Process-wide singletons**: the scenario registry, the session store, and
  the inference service are each a single instance per backend process —
  there is no multi-process or distributed coordination anywhere in this
  system. The session store's dict operations rely on Python's GIL for
  safety, not explicit locking; this is an accepted single-process MVP
  simplification, not a documented concurrency guarantee.

## 13. Security and error boundaries

Verified mechanisms only:

- **Input validation**: every REST/WS request body is validated via
  Pydantic (`extra="forbid"` on every request model) or, for
  `POST /ml/predict`, a hand-written validator with stable machine-readable
  error codes (`docs/api.md`).
- **Path-traversal protection**: `{scenario_id}`/`{session_id}` path
  parameters are used exclusively as dictionary keys into already-loaded,
  in-memory registries — never to construct a filesystem path.
- **Sanitized errors**: both error-body shapes (`{"error": {...}}` and
  FastAPI's `{"detail": "..."}`) are always human-authored, never a raw
  exception message or stack trace.
- **WebSocket close codes**: `4404`/`4409` communicate failure reasons
  without leaking internal state.
- **CORS**: restricted to an explicit allow-list (`STENTGUARD_CORS_ORIGINS`,
  default one origin), `allow_credentials=False`, methods limited to
  `GET`/`POST`, headers limited to `Content-Type`. This governs HTTP only —
  the WebSocket handshake's origin is not separately restricted (Starlette's
  `CORSMiddleware` does not apply the browser fetch/XHR CORS model to
  WebSocket upgrades).
- **Secrets**: none required or handled anywhere in this system;
  `.env.example` documents only non-secret configuration.
- **Not implemented** (by explicit architectural non-goal, not oversight):
  authentication, authorization, and rate limiting. Every endpoint is open.
- **Prediction disclaimer (RESOLVED, Phase 10 Step 2)**: both
  `POST /ml/predict`'s response and the WebSocket's `ml_prediction` field now
  carry an explicit `disclaimer` string field, satisfying the architecture's
  requirement that any API response carrying a prediction include the
  non-clinical disclaimer. See §16.C.

## 14. Reproducibility model

- **Frozen model artifact**: `models/random_forest_v1/{model.joblib,
  manifest.json}`. The manifest records exact hyperparameters, feature
  schema/order, class labels, random seed, the full selection/refit/test
  evaluation, dataset provenance (version + SHA-256 of the exact
  `features.parquet`/`metadata.json` used), and software versions.
  `load_model` re-validates every one of these on every load.
- **Dataset provenance**: `data/processed/.../{features.parquet,
  metadata.json}` are gitignored but content-hashed inside the model
  manifest above, so a mismatch between the two is detectable, not silent.
- **Experiment records**: committed, pointer-plus-summary manifests for both
  the dataset-generation and model-training runs (§10), each carrying
  SHA-256 hashes of the artifacts they reference.
- **Deterministic evaluation/plots**: feature-importance/calibration
  computation and their SVG rendering are pure functions of an
  already-fitted model and a fixed validation split — re-running them
  produces byte-identical output (no timestamp, run id, or randomness is
  embedded).
- **Scope of determinism**: results are deterministic for a fixed seed and
  the pinned library versions in `requirements-lock.txt`; metrics reproduce
  across versions, but artifact hashes and `created_at` timestamps do not.
  The SHA-256 values in `experiments/` identify the committed artifacts; a
  regeneration under different numpy/scikit-learn/joblib versions yields the
  same metrics with different hashes.
- **What is a mechanism vs. a demonstrated guarantee**: `persistence.
  build_and_save_final_model` refuses to persist a result if reproducing the
  selection step ever disagrees with the already-approved winner
  (`random_forest`) — this is a real, code-enforced consistency check, not
  just documentation. There is, however, no automated CI step in this
  repository that regenerates the dataset and model from scratch and diffs
  the result against the committed artifacts end-to-end; reproducibility
  here is a verified-on-load/verified-on-persist mechanism, not a
  continuously re-demonstrated one.

## 15. Testing architecture

| Layer | Location | Establishes |
|---|---|---|
| Simulation unit | `tests/simulation/` | Analytical limits, monotonicity, conservation, determinism, numerical safety against invalid input |
| Dataset unit | `tests/datasets/` | Windowing/feature-extraction correctness, split/case-grouping integrity, schema/leakage enforcement |
| ML unit | `tests/ml/` | Training/selection isolation (train/val/test never cross-contaminate), persistence round-trip, feature importance, calibration, experiment-record contents |
| Backend contract | `tests/backend/` | Per-router request/response shape, CORS, health semantics, `POST /ml/predict` validation-error codes |
| Integration | `tests/integration/` (6 modules) | Full user journeys through the real in-process FastAPI app with zero mocking — health → scenario discovery → session start → live WS streaming (including the real frozen model's `ml_prediction`) → metrics → stop; plus targeted cross-cutting checks: REST response contracts against the frontend's own TypeScript types, the full documented endpoint surface, model-metadata-vs-live-model agreement, and singleton consistency across all four call sites of `InferenceService` |
| Frontend | `frontend/src/**/*.test.ts(x)` | Component rendering, hooks, the typed API client, WebSocket message handling |

The integration suite's defining property (see each module's own docstring)
is that it never mocks the simulation engine, the frozen model, or the
FastAPI app — every test exercises the real code path a real frontend client
would traverse. Browser/E2E testing (Playwright) is explicitly Advanced
scope and is not installed or configured anywhere in this repository — a
correctly-deferred gap, not an oversight.

## 16. As-built vs. architecture draft — reconciliation

This section exists because the draft (`docs/STENTGUARD_ARCHITECTURE_DRAFT.md`)
is a design-time proposal, not a record of what was actually built. Every
item below was verified by direct inspection of code, not inferred.

### A. Simulation geometry

**Draft**: Section 24's illustrative WebSocket payload includes
`"geometry": {"nodes": [...]}`, implying a spatial node mesh; Section 11's
original model was a 3-node RC-network integrated with `scipy.solve_ivp`.

**As-built**: the implemented *physics* model (`docs/mathematical_model.md`)
is purely algebraic, has no spatial discretization within a segment, and no
physics node mesh anywhere. `GeometrySummary` reports four lumped scalars
(`baseline_radius_mm`, `effective_radius_mm`, `vessel_length_mm`,
`stenosis_length_mm`). This is documented in `docs/mathematical_model.md` §1
as an explicit, approved supersession — not an unintentional gap — but the
node-mesh framing in Section 24's example should be read as aspirational/
historical, never as a description of the *physics engine's* current
behavior. Separately, and added later (Core Phase 2F, §7a), a real
*visualization*-only spatial payload (`StreamFrame.vessel_geometry`, 21
boundary points) was added purely for rendering — it is derived geometry,
not a second physics computation, and carries real pressure/velocity values
at only its two true endpoints. Section 24's illustrative example is
therefore closer to true for the *rendering* layer than it ever was
intended to be for the physics layer, purely by later, independent addition.

### B. Scenario fields

**Draft**: Section 12's worked YAML example includes
`stenosis.location_frac`, `stent.recovery_factor`, and
`stent.compliance_factor`.

**As-built**: none of the three exist in `ScenarioConfig`
(`backend/app/schemas/scenario.py`). `location_frac` has no analog anywhere
in `simulation/` (no position-along-vessel concept). The two stent factors
were never implemented as separate radius/compliance effects; the actual
stent effect is one scalar, `stent.effectiveness`
(`physics.stent.apply_stent`'s `stent_effectiveness` parameter), applied
directly to the stenosis percentage. This is an adaptation, documented in
the schema's own module docstring — not silent drift.

### C. Prediction disclaimer — RESOLVED (Phase 10 Step 2)

**Draft**: Sections 6/38 require the non-clinical disclaimer to appear "in
the UI, in API responses that carry a prediction, and in every methodology
document."

**As-built**: implemented for the UI (`DisclaimerBanner`, always rendered)
and for methodology documents (this document, plus `docs/mathematical_model.md`,
`docs/ml_methodology.md`, `docs/limitations.md`, all carrying the disclaimer).

**History**: Phase 9's documentation audit found this genuinely unmet for
API responses — neither `MLPredictResponse` (`POST /ml/predict`) nor
`MLPredictionFrame` (the WS `ml_prediction` field) carried a disclaimer
string or field; the text existed only in the FastAPI app's OpenAPI
`description`, not in either response body. Phase 10 Step 1 identified this
as the sole approved Step 2 target; Phase 10 Step 2 closed it.

**Current state**: both `MLPredictResponse.disclaimer` and
`MLPredictionFrame.disclaimer` are now real, always-populated string fields,
sourced from a single canonical constant
(`backend.app.schemas.inference.NON_CLINICAL_DISCLAIMER`) that both modules
import — the two surfaces cannot independently drift. Verified by dedicated
backend contract tests (`tests/backend/test_ml_predict.py`,
`tests/backend/test_simulation_stream.py`, including a cross-surface
byte-equality check) and exercised end-to-end by
`tests/integration/test_full_scenario_flow.py`. See `docs/api.md` for the
exact field contract.

### D. Experiment metrics completeness — RESOLVED (Phase 10 Step 3)

**Draft**: Section 30 describes an experiment record's `metrics.json` as
"evaluation metrics summary," without specifying exactly which metrics.

**As-built**: `ml.stentguard_ml.experiment_record.py`'s own module docstring
states that a "Phase 8 Step 2" change persists feature-importance and
calibration data into `metrics.json`.

**History**: through Phase 9, the committed
`experiments/exp_0.1.0_random_forest_v1/metrics.json` did not contain those
fields — only `selection_metric`, `tie_break_metric`, `selected_candidate`,
`candidates_val_metrics`, `final_test_metrics`, `split_counts` — even though
the underlying SVG plots (`plots/feature_importance.svg`,
`plots/calibration.svg`) were already committed and generated from the same
analysis functions. Phase 9 documented this as a real inconsistency between
the code's own self-description and the canonical frozen record. Phase 10
Step 1 identified it as the second (frozen-artifact-constrained) candidate
gap; Phase 10 Step 3 closed it.

**Current state**: `metrics.json` was regenerated by calling the existing,
unmodified `write_experiment_record(...)` against the unchanged frozen model
(`models/random_forest_v1/model.joblib`) and the unchanged frozen validation
split — no retraining, no dataset regeneration, no new evaluation algorithm.
It now contains `feature_importance` and `calibration`, verified
byte-for-value identical to an independent direct recomputation via
`analyze_random_forest_importance`/`analyze_random_forest_calibration`, and
identical to the reports the two already-committed SVGs were rendered from
(confirmed by re-rendering both SVGs in memory and comparing byte-for-byte
to the files on disk — unchanged, not regenerated). The six pre-existing
fields are preserved exactly. One incidental side effect was found and
corrected: `write_experiment_record` also rewrites
`experiments/exp_0.1.0_random_forest_v1/manifest.json` with a fresh
`created_at` timestamp on every call (all other fields deterministic); since
only `metrics.json` was authorized to change, that file was restored to its
exact original bytes after regeneration (verified by SHA-256 equality to the
pre-change hash) — `experiment_record.py` itself was not modified. See
`docs/ml_methodology.md` §7, `docs/limitations.md`.

### E. Minor: package boundary not in the original table

**Draft**: Section 31's directory-ownership table does not list a top-level
`datasets/` package (dataset artifacts were expected under `data/` only).

**As-built**: `datasets/stentguard_datasets/` is a real, separate top-level
Python package holding dataset *code* (schema, windowing, splitting,
validation) — `data/` holds only generated *artifacts*. This is a reasonable
extension consistent with the draft's own "no domain logic in the wrong
layer" principle, not a violation of it, but it is additive relative to
Section 31 and worth naming explicitly.

## 17. Real vs. simulated vs. derived vs. predicted

Every value a client can observe, classified by its actual origin (verified
against the source module in each row, not assumed from field naming):

| Field / element | Source | Category | Used by physics? | Used by ML? | Used by visualization? |
|---|---|---|---|---|---|
| `vessels.baseline_radius_mm`/`baseline_length_mm` | User-entered via `ClinicalContextPanel` → SQLite | REAL CLINICAL (synthetic demo data, never real PHI) | Yes (§8a) | No | No |
| `lesions.severity_pct`/`length_mm` | User-entered → SQLite | REAL CLINICAL | Yes, if vessel-linked (§8a) | No | No |
| `lesions.location_frac`, `stents.location_frac` | User-entered → SQLite | REAL CLINICAL, STORED ONLY | No | No | No |
| `stents.effectiveness`, `deployment_state` | User-entered → SQLite | REAL CLINICAL | Yes, if deployed + vessel-linked (§8a) | No | No |
| `config/scenarios/*.yaml` preset values | Committed config file | STATIC CONFIGURATION | Yes (§8) | No | No |
| `SimulationResult.{time,flow,pressure,velocity,pressure_drop}` | `run_simulation` (real algebraic solver) | SIMULATED | — (is physics output) | Feature source (windowed) | Two endpoint values only |
| `summary_metrics` (`GET /metrics/{id}`) | Aggregated from the above, at session start | SIMULATED (derived aggregate, no re-simulation) | No | No | No |
| Dense `VesselState` geometry (`s_frac`, `x_mm`, `y_mm`, `radius_mm`, all 21 nodes) | `dense_vessel_state_from_result`/`stenosis_profile`/`vessel_geometry` | DERIVED (real narrowing shape, schematic layout — see §7a) | No | No | Yes |
| Dense-node `pressure_mmhg`/`velocity_m_s` (19 interior nodes) | — | NOT MODELED (explicitly `None`, never fabricated) | — | — | — |
| Dense-node `pressure_mmhg`/`velocity_m_s` (2 endpoint nodes) | Same `SimulationResult` values above | SIMULATED | — | — | Yes |
| `ml_prediction.flow_state`/`.confidence` | `InferenceService.predict()` on the frozen Random Forest | ML PREDICTED | No | — (is the ML output) | Yes (status dot, ML panel) |
| `measurements`/`predictions`/`events` (SQLite, monitoring-linked sessions only) | Throttled copies of the above, written by `simulation_stream._record_monitoring_snapshot` | SIMULATED / ML PREDICTED (persisted copies, not independently computed) | No | No | Read path only (`GET .../measurements` etc.) |
| Centerline undulation, lumen fill color, flow-state status-dot color | Fixed constants in `vessel_geometry.py`/`VesselCanvas.tsx` | STATIC CONFIGURATION | No | No | Yes (decorative/layout only) |

## 18. Claims audit

Assessed against the actual, verified implementation above — not against
intent or aspiration. Each common project-description term is classified
`SUPPORTED`, `PARTIALLY SUPPORTED`, or `NOT ESTABLISHED`.

| Claim | Status | Basis |
|---|---|---|
| "Real-time streaming" | **PARTIALLY SUPPORTED** — precise term: *real-time streaming/replay of a precomputed simulation*. The full trajectory is computed synchronously and cached at session-start time (§7, §12); the WebSocket then replays it paced at a fixed 25 Hz / 1:1 sim-to-wall-clock ratio (§6). There is no incremental/live solver step happening per tick. |
| "Patient-specific simulation" | **SUPPORTED**, with a stated boundary — the simulated `ScenarioConfig` genuinely derives from a real vessel's own recorded lesion/stent rows (§8a), verified causally (changing a recorded severity/effectiveness changes the resulting simulation's output). Not patient-specific in the sense of real anatomy, calibrated parameters, or validated physiology (`docs/mathematical_model.md` §5) — "patient-specific" describes which recorded clinical values feed the model, not clinical fidelity of the model itself. |
| "AI" / "machine learning" | **SUPPORTED**, scope-limited — a real, trained `RandomForestClassifier` (`docs/ml_methodology.md`) classifies windowed simulated signals into one of four synthetic severity classes. Not deep learning, not a diagnostic AI, and trained/evaluated entirely on synthetic simulator output, never real patient signals. |
| "Clinical monitoring" | **PARTIALLY SUPPORTED** — a real Patient→Procedure→Vessel→Lesion→Stent→MonitoringSession→live-stream pipeline exists and functions end-to-end (§8a, §11). It is explicitly **not** clinical monitoring of a real patient: every disclaimer in this repository states the system "does not diagnose, does not measure a real patient." |
| "Hemodynamics" | **PARTIALLY SUPPORTED** — real, algebraic Hagen–Poiseuille-inspired pressure/flow/resistance relationships (`docs/mathematical_model.md` §3) genuinely respond to stenosis/stent parameters. Not a spatially-resolved hemodynamic field, not CFD, not validated against measured hemodynamic data. |
| "Prediction" | **SUPPORTED**, with the disclaimer always attached — `ml_prediction`/`POST /ml/predict` return a real model output (`predict_proba`-derived confidence), always paired with `NON_CLINICAL_DISCLAIMER` (§13, §16.C). Never a diagnostic probability. |
| "3D" | **NOT ESTABLISHED**. The physics model is 0D (§7); the visualization is a 2D layout (`vessel_geometry.py`'s own module docstring: "a plain 2D Cartesian model/layout space... explicitly NOT screen pixels"). No 3D representation exists anywhere in this repository. |
| "CFD" | **NOT ESTABLISHED** — explicitly and repeatedly disclaimed as *not* CFD in `docs/mathematical_model.md` §5 and `docs/limitations.md`. No mesh, no Navier–Stokes, no turbulence model. |
| "Accuracy" (of the ML classifier) | **SUPPORTED for the stated, narrow claim only** — 0.9225 test accuracy is a real, reproducible number (`docs/ml_methodology.md` §6) for classifying *synthetic simulator output* into synthetic severity classes. It is not, and must never be presented as, diagnostic accuracy against real patient outcomes — no such evaluation exists anywhere in this repository. |

## 19. Related documents

- [`docs/api.md`](api.md) — full REST + WebSocket contract reference.
- [`docs/ml_methodology.md`](ml_methodology.md) — dataset, features,
  training/selection methodology, and actual results.
- [`docs/simulation_methodology.md`](simulation_methodology.md) — session
  lifecycle, streaming, and the link into ML inference.
- [`docs/mathematical_model.md`](mathematical_model.md) — the physics
  equations and parameter provenance.
- [`docs/limitations.md`](limitations.md) — the complete, evidence-based
  catalog of what this system does and does not establish.
- [`docs/STENTGUARD_ARCHITECTURE_DRAFT.md`](STENTGUARD_ARCHITECTURE_DRAFT.md) —
  the original design-time proposal; authoritative for design rationale, not
  for current behavior where §16 above notes a difference.
