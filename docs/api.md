# StentGuard API Reference

> **Not a medical device.** Every prediction-carrying response documented
> below (`POST /ml/predict`, `ml_prediction` in the WebSocket stream) is a
> synthetic classification signal from a model trained only on simulated
> data — never a diagnosis. `confidence` is the model's own `predict_proba`
> value, never a diagnostic probability. Both response bodies also carry an
> explicit `disclaimer` field (Section 6/38, closed in Phase 10 Step 2) with
> this same non-clinical framing, in addition to it appearing in the FastAPI
> app description (`GET /openapi.json`/Swagger UI) and the frontend's
> `DisclaimerBanner`.

This reference describes the implemented FastAPI backend
(`backend/app/`), verified against its Pydantic schemas, the routers that
serve them, and the frontend's own typed client
(`frontend/src/api/{types,client}.ts`). It complements, and does not
replace, the live auto-generated OpenAPI docs at `GET /openapi.json` (or
`/docs`) when the backend is running.

**Base URL**: `http://localhost:8000` by default (`VITE_API_BASE_URL` on the
frontend side; the backend's bind host/port are whatever the `uvicorn`
invocation passes — there is no `STENTGUARD_HOST`/`STENTGUARD_PORT` setting,
see `.env.example`).

**Authentication**: none. There is no auth mechanism anywhere in this
backend — every endpoint below is unauthenticated. This is an accepted MVP
scope limitation (see `docs/limitations.md`), not an oversight.

**CORS**: restricted to `STENTGUARD_CORS_ORIGINS` (default
`http://localhost:5173`, comma-separated for multiple origins),
`allow_credentials=False`, methods limited to `GET`/`POST`, headers limited
to `Content-Type`.

**Error shapes**: two distinct bodies exist, both already sanitized (never a
stack trace or filesystem path):

| Shape | When |
|---|---|
| `{"error": {"code": "...", "message": "..."}}` | Raised by `InferenceRequestError` (currently only `POST /ml/predict`'s validation), mapped to HTTP 422 |
| `{"detail": "..."}` | FastAPI's own default for a plain `HTTPException` (404s below) |

---

## REST endpoints

### `GET /health`

Liveness/readiness. Never loads the model, a dataset, or any artifact as a
side effect of being called.

**Response** `HealthResponse`:

| Field | Type | Description |
|---|---|---|
| `status` | string | Always `"ok"` if this endpoint could respond at all |
| `model_service_loaded` | boolean | Whether the frozen model has already been loaded by a prior request to `/ml/*` or `/datasets` |

### `GET /scenarios`

Lists the already-validated scenario configs from `config/scenarios/*.yaml`,
in deterministic order. Never reloads or revalidates per request.

**Response** `ScenarioListResponse`: `{ "scenarios": ScenarioSummary[] }`
where `ScenarioSummary` = `{ id, label, tags[] }`.

### `GET /scenarios/{scenario_id}`

Full config for one scenario. `{scenario_id}` is a lookup key into an
in-memory dict only — never used to construct a filesystem path, so it
cannot be used for path traversal.

**Response** `ScenarioConfig`:

| Field | Type | Notes |
|---|---|---|
| `id` | string | Matches the YAML's own `id:` field |
| `label` | string | Human-readable name |
| `vessel` | `{radius_mm, length_mm}` | Both `> 0` |
| `stenosis` | `{severity_pct, length_mm}` | `0 <= severity_pct < 100` |
| `stent` | `{present, effectiveness}` | `effectiveness` required (`0..1`) when `present=true`, must be omitted when `false` |
| `heart_rate_bpm` | float | `> 0` |
| `duration_s` | float | `> 0` |
| `tags` | string[] | Free-form |

**Errors**: `404` if `scenario_id` is not registered.

### `POST /simulation/start`

Runs the real simulator for the named scenario synchronously (a few
milliseconds) and registers a new in-memory session for it. Never trains a
model, never regenerates a dataset.

**Request** `SimulationStartRequest`: `{ "scenario_id": "<registered id>" }`
(`extra="forbid"`).

**Response** `SimulationStartResponse`:

| Field | Type |
|---|---|
| `session_id` | string (UUID) |
| `scenario_id` | string |
| `status` | `"running"` \| `"stopped"` |
| `ws_url` | string — relative path, e.g. `/simulation/{session_id}/stream` |

**Errors**: `404` if `scenario_id` is not registered.

### `POST /simulation/{session_id}/stop`

Ends a session. Idempotent — stopping an already-stopped session returns its
current status rather than erroring.

**Response** `SimulationStopResponse`: `{ session_id, status }`.

**Errors**: `404` if `session_id` does not exist.

### `WS /simulation/{session_id}/stream`

Replays the session's already-computed trajectory at a paced ~25 Hz,
1:1 sim-time:wall-clock rate (see `docs/simulation_methodology.md` §5 for the
full pacing/backpressure design).

**Server → client**, one `StreamFrame` per tick:

```json
{
  "t": 3.48,
  "pressure": { "proximal": 118.2, "distal": 60.0 },
  "flow": { "proximal": 4.1, "distal": 4.1 },
  "geometry": {
    "baseline_radius_mm": 2.0,
    "effective_radius_mm": 0.4,
    "vessel_length_mm": 40.0,
    "stenosis_length_mm": 6.0
  },
  "ml_prediction": {
    "flow_state": "severe",
    "confidence": 0.91,
    "disclaimer": "Not a medical device. This is a synthetic, physics-simulator-trained classification signal, never a diagnosis. Confidence is a model confidence signal, never a diagnostic probability or a claim of medical certainty."
  },
  "ml_available": true,
  "vessel_geometry": {
    "points": [{ "s_frac": 0.0, "upper_x_mm": 0.0, "upper_y_mm": 2.0, "lower_x_mm": 0.0, "lower_y_mm": -2.0 }],
    "stenosis_s_start_frac": 0.47,
    "stenosis_s_end_frac": 0.53,
    "stent_present": false,
    "stent_effectiveness": null
  }
}
```

Notes on fields that differ from the architecture draft's illustrative
example (documented as adaptations, not accidental drift — see
`backend/app/schemas/simulation.py`):

- `pressure.distal` is the fixed reference/outlet pressure (constant across
  the run), not a second simulated time series.
- `flow.distal` always equals `flow.proximal` — this is a single
  non-branching, non-compliant lumped segment, so flow is conserved along its
  length at every instant.
- `geometry` is lumped scalars, never a spatial node array — the model has no
  spatial mesh.
- `ml_prediction` is `null` until the first complete post-warmup feature
  window exists for this session (see `docs/ml_methodology.md` §2). Once
  present, its `disclaimer` field is always populated — the exact same
  `backend.app.schemas.inference.NON_CLINICAL_DISCLAIMER` constant
  `POST /ml/predict`'s own `disclaimer` field uses (Phase 10 Step 2).
- `ml_available` (Core ML integration) is `false` only when the inference
  subsystem itself failed to load or raised while scoring — distinct from
  `ml_prediction === null` while this stays `true` (still warming up).
  Defaults `true` when absent, for a fixture/client that predates the field.
- `vessel_geometry` (Core Phase 2F) is the canonical, backend-derived vessel
  shape for rendering — computed once per WS connection and identical on
  every frame of a session (the model's shape does not vary over a run).
  `points` spans `s_frac` 0.0 (proximal) to 1.0 (distal); `stenosis_s_start
  _frac`/`stenosis_s_end_frac` are `null` for a healthy vessel; `stent
  _present`/`stent_effectiveness` are the one real stent-presence signal —
  there is no stent *location* field (real stent-location modeling is out
  of scope). `null` only for a session whose shape could not be derived,
  or a fixture/client that predates the field.

**Client → server**, optional control messages (`extra="forbid"` — nothing
else is accepted):

```json
{ "action": "pause" }
{ "action": "resume" }
{ "action": "stop" }
```

**Close codes**: `4404` (unknown `session_id`), `4409` (session already
stopped). A normal close occurs when the trajectory finishes playing, the
session is stopped, or the client disconnects.

### `GET /metrics/{session_id}`

Read-only summary over the trajectory already cached at session start.
Identical whether the session is `running` or `stopped`.

**Response** `SessionMetrics` (all pressure/flow/velocity fields in the
`units` map, i.e. mmHg / mL/s / m/s unless noted):

| Field | Description |
|---|---|
| `session_id`, `scenario_id`, `status` | Identity/status |
| `mean_flow`, `peak_flow`, `min_flow` | Flow-rate summary |
| `mean_pressure`, `min_pressure`, `max_pressure` | Inlet pressure summary |
| `mean_velocity_baseline`, `peak_velocity_baseline` | Baseline-segment velocity |
| `mean_velocity_stenosis`, `peak_velocity_stenosis` | Stenosis-segment velocity |
| `mean_pressure_drop`, `max_pressure_drop` | Total pressure drop |
| `mean_pressure_drop_baseline` | Portion attributable to the baseline segment |
| `mean_pressure_drop_stenosis_extra` | Additional portion attributable to the stenosis |
| `stenosis_percentage` | Actual (post-stent, if applicable) percentage used |
| `resistance_total_pa_s_m3` | Constant-in-time total resistance, **SI units** (Pa·s/m³) — the only field not in the display-unit set |
| `units` | Display-unit map for the fields above |

Not included, by explicit documented scope decision (not oversight): the
Simulated Pressure Ratio (Core scope, not MVP) and wall shear stress (never
implemented anywhere in `simulation/`, and computing it fresh in the backend
would violate the "physics lives in `simulation/`" rule).

**Errors**: `404` if `session_id` does not exist.

### `POST /ml/predict`

Runs the frozen production Random Forest against one already-windowed
17-feature vector. No training, refitting, model selection, calibration, or
dataset access happens on this path.

**Request**: a flat JSON object with exactly the 17
`MODEL_FEATURE_COLUMNS` keys (see `docs/ml_methodology.md` §3), each a
number — extra, missing, non-numeric, `NaN`, or infinite values are
rejected.

**Response** `MLPredictResponse`:

| Field | Type | Notes |
|---|---|---|
| `flow_state` | string | One of `healthy`/`mild`/`moderate`/`severe` |
| `confidence` | float `[0,1]` | The model's own `predict_proba` value for the predicted class — a model-confidence signal, never a diagnostic probability |
| `model_version` | string | e.g. `"random_forest_v1"` |
| `disclaimer` | string | Always populated. The canonical non-clinical disclaimer (Section 6/38, Phase 10 Step 2) — byte-identical to the WebSocket stream's own `ml_prediction.disclaimer`; both import the same `backend.app.schemas.inference.NON_CLINICAL_DISCLAIMER` constant |

**Errors** (`422`, body shape `{"error": {"code", "message"}}`):

| `code` | Cause |
|---|---|
| `invalid_payload` | Body is not a JSON object |
| `missing_features` | One or more of the 17 required features absent |
| `unknown_features` | An extra key not in the approved 17 |
| `leakage_feature` | The extra key is a known ground-truth/leakage column |
| `bookkeeping_feature` | The extra key is a known bookkeeping column (e.g. `run_id`) |
| `non_numeric_feature` | A value is not a number (including `bool`/string/`null`) |
| `nan_feature` | A value is `NaN` |
| `infinite_feature` | A value is `+Inf`/`-Inf` |

### `GET /ml/models`

Informational: describes the model(s) currently served. Never trains,
refits, selects, evaluates, or touches a dataset split.

**Response** `ModelsResponse`: `{ "models": ModelInfo[] }` — currently always
exactly one entry, the single process-wide production model. `ModelInfo`
fields: `model_version`, `model_type`, `dataset_version`, `class_labels[]`,
`feature_names[]` (canonical order), `n_features`, `hyperparameters`,
`final_test_metrics` (the frozen test-split evaluation from
`docs/ml_methodology.md` §6), `software_versions`, `created_at`. Filesystem
paths and content hashes are deliberately excluded.

### `GET /datasets`

Informational: version/size/class-balance metadata for the dataset the
currently-served model was trained against, read directly from its
dataset-generation experiment record. Never regenerates or recomputes
anything.

**Response** `DatasetsResponse`: `{ "datasets": DatasetInfo[] }` — currently
always exactly one entry. `DatasetInfo` fields: `dataset_version`, `size`,
`class_balance` (per-class run counts), `total_runs`, `feature_rows`,
`split_case_counts`, `sim_engine_version`, `generator_version`, `created_at`.
Filesystem-path fields (`artifacts` in the underlying record) are excluded.

---

## Core clinical/monitoring endpoints

Core Phase 1/2 adds a persisted (SQLite, `data/core/stentguard_core.sqlite3`)
patient/procedure/vessel/monitoring-session domain, entirely additive to the
MVP endpoints above — none of these share a path prefix with an MVP route,
and none of the MVP endpoints change behavior because this layer exists.
Since Core Phase 2I (`backend/app/services/clinical_scenario.py`), a
`vessel_id`-bearing `MonitoringSession` genuinely derives its simulated
`ScenarioConfig` from that vessel's own recorded lesion/stent rows (see
`docs/architecture.md` §8a for the full mapping) — this supersedes the
earlier Phase 2H boundary where clinical values were display-only; see
`docs/limitations.md`'s "Core clinical/monitoring layer limitations" for the
current, precise behavior (latest-lesion/latest-deployed-stent selection,
the 0.85 NULL-effectiveness fallback, and what still isn't modeled).
`MonitoringSession` still never duplicates `SimulationSession`'s runtime
data — it only points at it (`simulation_session_id`). All records are
synthetic research/demo data, never real PHI. Mirrored field-for-field in
`frontend/src/api/coreTypes.ts` / `coreClient.ts`.

| Endpoint | Purpose |
|---|---|
| `POST /patients` | Create a patient record (`label`, optional `age_years`/`sex`/`notes`) |
| `GET /patients` | List all patients |
| `GET /patients/{id}` | Retrieve one patient — `404` if unknown |
| `POST /procedures` | Create a procedure for an existing patient |
| `GET /procedures/{id}` | Retrieve one procedure |
| `GET /patients/{id}/procedures` | List a patient's procedures |
| `POST /vessels` | Create a vessel for a patient (and optionally a procedure it belongs to) |
| `GET /vessels/{id}` | Retrieve one vessel |
| `GET /vessels/{id}/state` | Vessel plus its current lesion(s)/stent(s) — the one read `ClinicalContextPanel`/`VesselSummary` use |
| `POST /vessels/{id}/lesions` | Record a lesion (`severity_pct`, `length_mm`, optional `location_frac`) |
| `POST /vessels/{id}/stents` | Record a stent (`model_name`, `effectiveness`, optional `location_frac`) |
| `GET /procedures/{id}/vessels` | List vessels recorded for a procedure |
| `POST /monitoring/sessions` | Create a monitoring session (status `created`), optionally linked to a `procedure_id` and to exactly one of `vessel_id` (patient-specific clinical path) or `scenario_id` (standalone preset path) — the two are mutually exclusive (422 if both given) |
| `GET /monitoring/sessions/{id}` | Retrieve one monitoring session |
| `GET /patients/{id}/monitoring-sessions` | List a patient's monitoring sessions |
| `POST /monitoring/sessions/{id}/start` | Transition `created` → `running`. If the session has a `vessel_id` and no `simulation_session_id` yet, derives a `ScenarioConfig` from that vessel's recorded lesion/stent data (`docs/architecture.md` §8a) and starts a real simulation session for it. Else, if it has a `scenario_id` and no `simulation_session_id` yet, starts a real simulation session for that preset. Either way, `simulation_session_id`/`ws_url` are set on the response. |
| `POST /monitoring/sessions/{id}/stop` | Transition `running` → `stopped` |
| `GET /monitoring/sessions/by-simulation/{simulation_session_id}` | Reverse lookup: which patient/procedure a live `simulation_session_id` belongs to — `404` if none, `simulation_session_live: false` (not an error) if the link is real but the in-memory simulation session is gone |
| `GET /monitoring/sessions/{id}/measurements` | All persisted measurement rows for a session (throttled to ≤1/simulated-second — see `docs/limitations.md`) |
| `GET /monitoring/sessions/{id}/measurements/recent` | Most recent `limit` (default 50) measurements |
| `GET /monitoring/sessions/{id}/predictions` | Persisted prediction history (one row per changed flow-state classification) |
| `GET /monitoring/sessions/{id}/events` | Persisted event history (currently only `flow_state_severe` transitions) |

**Errors**: `404` for any unknown id, or a `procedure_id`/`vessel_id` that
does not belong to the given `patient_id`; `409` for an invalid
`MonitoringSession` status transition (e.g. starting an already-`running`
session); `422` for `vessel_id` and `scenario_id` given together on create,
for a `lesions.length_mm` exceeding its vessel's `baseline_length_mm` (on
`POST /vessels/{id}/lesions` or, defensively, at start time), or for any
other request-body validation failure.

---

## Frontend client coverage

`frontend/src/api/client.ts` wraps every MVP endpoint above except
`POST /ml/predict` (the frontend never assembles a feature window itself —
see `docs/simulation_methodology.md` §6 for why the WebSocket's own
`ml_prediction` is the sole prediction path the UI uses). Every function
returns `ApiResult<T> = { ok: true, data: T } | { ok: false, error: ApiError }`,
with `ApiError.kind` distinguishing a request that never reached the server
(`"network"`), a non-2xx response (`"http"`), or a 2xx response with an
unparsable body (`"parse"`).

`frontend/src/api/coreClient.ts` wraps every Core clinical/monitoring
endpoint above (same `ApiResult<T>` convention, same base URL) — consumed
by `ClinicalContextPanel`/`SimulationPanel`, never a second, competing HTTP
client.
