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

Streams the session at a paced ~25 Hz, 1:1 sim-time:wall-clock rate (see
`docs/simulation_methodology.md` §5 for the pacing/backpressure design),
**continuously, until the client sends `stop`, the session is stopped via
REST, or the client disconnects**. The first pass replays the cached
trajectory; after that the stream repeats the largest whole number of
post-warm-up cardiac cycles the trajectory contains (at 75 bpm and the
default 10 s duration: 10 cycles, `t` 1.6–9.6 s). `t` keeps increasing
monotonically, and because every simulated quantity is a function of the
periodic flow waveform, there is no jump in pressure or flow at the loop
boundary (`compute_loop_segment` / `stream_position` in
`backend/app/services/simulation_stream.py`). Only a degenerate trajectory
shorter than one cardiac cycle still ends when it has been played out.

**Pacing.** Frames go out on a fixed schedule, one every 40 ms (25 Hz),
measured from the start of the stream -- not "wait 40 ms after finishing
the previous frame", which let each frame's own work and the OS timer
granularity add up to ~19 Hz. `t` is read from the clock, so simulated time
tracks wall-clock time 1:1 either way (a 30 s test asserts the ratio is
within 5% of 1 and the rate at least 90% of 25 Hz). If two deadlines land
on the same 10 ms sample, the second frame is skipped rather than sent with
a repeated `t`. After a stall longer than one interval the schedule
restarts from the current time instead of sending a burst. ML scoring of a
new feature window (~130–220 ms) runs in a worker thread; until it returns,
frames keep the previous `ml_prediction` and its own `ml_window_index`, so
scoring never pauses the stream (it used to block it for about a quarter
of every 0.8 s beat).

**Server → client**, one `StreamFrame` per tick:

```json
{
  "t": 3.2600000000000002,
  "pressure": {
    "proximal": 61.91632463165562,
    "distal": 60.0
  },
  "flow": {
    "proximal": 2.363192399791636,
    "distal": 2.363192399791636
  },
  "geometry": {
    "baseline_radius_mm": 2.0,
    "effective_radius_mm": 0.8799999999999999,
    "vessel_length_mm": 40.0,
    "stenosis_length_mm": 6.0
  },
  "ml_prediction": {
    "flow_state": "moderate",
    "confidence": 1.0,
    "disclaimer": "Not a medical device. This is a synthetic, physics-simulator-trained classification signal, never a diagnosis. Confidence is a model confidence signal, never a diagnostic probability or a claim of medical certainty."
  },
  "ml_available": true,
  "vessel_geometry": {
    "points": [
      {
        "s_frac": 0.0,
        "upper_x_mm": -0.6609834311046997,
        "upper_y_mm": 1.8876177854123588,
        "lower_x_mm": 0.6609834311046997,
        "lower_y_mm": -1.8876177854123588
      },
      "..."
    ],
    "stenosis_s_start_frac": 0.425,
    "stenosis_s_end_frac": 0.575,
    "stent_present": true,
    "stent_effectiveness": 0.3
  },
  "velocity": {
    "baseline_m_s": 0.1880568759520187,
    "stenosis_m_s": 0.9713681609091877
  },
  "reference": {
    "label": "Healthy reference (simulated)",
    "pressure": {
      "proximal": 60.394953010505134,
      "distal": 60.0
    },
    "flow": {
      "proximal": 2.363192399791636,
      "distal": 2.363192399791636
    },
    "velocity": {
      "baseline_m_s": 0.1880568759520187,
      "stenosis_m_s": 0.1880568759520187
    },
    "geometry": {
      "baseline_radius_mm": 2.0,
      "effective_radius_mm": 2.0,
      "vessel_length_mm": 40.0,
      "stenosis_length_mm": 6.0
    },
    "vessel_geometry": {
      "points": [
        {
          "s_frac": 0.0,
          "upper_x_mm": -0.6609834311046997,
          "upper_y_mm": 1.8876177854123588,
          "lower_x_mm": 0.6609834311046997,
          "lower_y_mm": -1.8876177854123588
        },
        "..."
      ],
      "stenosis_s_start_frac": null,
      "stenosis_s_end_frac": null,
      "stent_present": false,
      "stent_effectiveness": null
    }
  },
  "comparison": {
    "pressure_difference_mmhg": 1.521371621150486,
    "pressure_difference_pct": 2.519037676684437,
    "flow_difference_ml_s": 0.0,
    "flow_difference_pct": 0.0,
    "patient_pressure_drop_mmhg": 1.916324631655617,
    "reference_pressure_drop_mmhg": 0.39495301050513215,
    "pressure_drop_ratio": 4.852031965029712,
    "ml_flow_state": "moderate",
    "ml_confidence": 1.0,
    "status": "significantly deviating",
    "pressure_drop_difference_mmhg": 1.5213716211504849,
    "stenosis_velocity_difference_m_s": 0.783311284957169,
    "stenosis_velocity_ratio": 5.165289256198348,
    "ml_agrees_with_status": true,
    "summary": {
      "patient_stenosis_pct": 56.0,
      "reference_stenosis_pct": 0.0,
      "stenosis_difference_pct_points": 56.0,
      "patient_min_lumen_diameter_mm": 1.7599999999999998,
      "reference_min_lumen_diameter_mm": 4.0,
      "min_lumen_diameter_difference_mm": -2.24,
      "patient_lumen_area_mm2": 2.4328493509399354,
      "reference_lumen_area_mm2": 12.566370614359172,
      "lumen_area_difference_mm2": -10.133521263419237,
      "lumen_area_pct_of_reference": 19.359999999999996,
      "patient_peak_pressure_drop_mmhg": 2.270534116946562,
      "reference_peak_pressure_drop_mmhg": 0.467955308891428,
      "peak_pressure_drop_difference_mmhg": 1.802578808055134,
      "peak_pressure_drop_ratio": 4.852031965029713,
      "patient_peak_stenosis_velocity_m_s": 1.1509138446727971,
      "reference_peak_stenosis_velocity_m_s": 0.2228169203286535,
      "peak_stenosis_velocity_difference_m_s": 0.9280969243441436,
      "peak_stenosis_velocity_ratio": 5.1652892561983474,
      "patient_resistance_pa_s_m3": 108111481.97841054,
      "reference_resistance_pa_s_m3": 22281692.032865345,
      "resistance_ratio": 4.852031965029713,
      "within_healthy_range_max_ratio": 1.08,
      "deviating_max_ratio": 3.25
    },
    "progression": null,
    "trend": {
      "direction": "stable",
      "rate_per_s": -2.758318073602873e-16,
      "window_s": 3.22,
      "next_threshold": null,
      "seconds_to_next_threshold": null
    }
  },
  "ml_window_index": 0
}
```

(Values above are illustrative of the shape only.)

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
- `velocity` (monitoring redesign): the patient run's mean velocity in the
  unnarrowed segment and in the stenosis segment at this `t`, m/s.
- `reference` (monitoring redesign): the healthy reference run at the same
  `t` — the same vessel, heart rate and duration with 0% stenosis and no
  stent, simulated through the same `_run_scenario` → `simulate()` path
  (`backend/app/services/healthy_reference.py`). `label` is always
  `"Healthy reference (simulated)"`; it is never a real patient.
- `comparison` (monitoring redesign): computed in the backend
  (`backend/app/services/comparison.py`). Differences are patient minus
  reference; percentages are relative to the reference value.
  `pressure_drop_ratio` = patient total pressure drop / reference total
  pressure drop. In this 0D model both drops are the same flow waveform
  times a fixed resistance, so the ratio — and therefore `status` — is
  constant over a session. `flow_difference_*` is always 0, because flow
  is the imposed input of the model. `status` thresholds are synthetic and
  non-clinical: ratio ≤ 1.08 → `"within healthy range"`, ≤ 3.25 →
  `"deviating"`, above → `"significantly deviating"` (the default demo
  vessel's ratio at the 10% and 50% synthetic class boundaries).
  `ml_flow_state`/`ml_confidence` repeat the patient's current ML class.
  Comparison view additions (all computed in the backend; the frontend only
  displays them):
  - `pressure_drop_difference_mmhg`: patient minus reference total pressure
    drop at this `t`.
  - `stenosis_velocity_difference_m_s` / `stenosis_velocity_ratio`: patient
    minus / divided by reference velocity at the narrowest section at this
    `t` (the reference's narrowest section is its unnarrowed lumen).
  - `ml_agrees_with_status`: whether the ML class is in the same band as
    `status` (healthy ↔ within healthy range, mild ↔ deviating,
    moderate/severe ↔ significantly deviating — the thresholds sit at
    those class boundaries); `null` before the first prediction. The
    dashboard shows a neutral "the two methods disagree" note when `false`
    (e.g. Patient B: deviating at 1.10x, ML healthy at 0.68).
  - `summary` (`ComparisonSummary`): per-session patient / reference values,
    computed once per connection and repeated on every frame: narrowing
    after the stent (%), minimum lumen diameter (mm, 2 × effective
    radius), lumen area at the narrowest section (mm² and % of the
    reference), peak pressure drop and peak velocity at the narrowing
    (patient, reference, difference, ratio), total resistance (patient,
    reference, ratio), and the two status thresholds. Every value is read
    from the two cached `SimulationResult`s (`scenario.stenosis_percentage`,
    `parameters.effective_radius_m` / `effective_area_m2` /
    `resistance_total_pa_s_m3`, maxima of `pressure_drop.total` and
    `velocity.stenosis`) or is a difference/ratio/unit conversion of them —
    no physics in `backend/`. `peak_pressure_drop_ratio` equals
    `resistance_ratio` and every frame's `pressure_drop_ratio`, because the
    drop is flow × a fixed resistance.
- `ml_window_index` (monitoring redesign): index of the feature window the
  current `ml_prediction` was scored on, counted over the whole continuous
  session — it increases by one per cardiac cycle once windows start, and
  the prediction is re-scored for every new window. `null` before the
  first window completes.

All four redesign fields are additive and optional for older clients; the
Pydantic schemas, `frontend/src/api/types.ts` and the frontend's runtime
validation are kept field-for-field identical by
`tests/backend/test_stream_frame_schema_parity.py` and
`frontend/src/hooks/streamFrameParity.test.ts`.

**Simulated progression (time-compressed, synthetic).** For a
monitoring session whose stent has progression fields (see
`POST /vessels/{id}/stents`), the start precomputes a step plan
(`backend/app/services/progression.py`): one ordinary simulator run per
heartbeat with that beat's scheduled stent effectiveness, through the same
`_run_scenario` → `simulate_after_stent()` path, each changing residual
narrowing by at most 1 percentage point (a schedule too fast for that is
stretched). Patient E's 120 s plan is 152 steps, measured at 0.27 to 0.33 s over six repeated builds on 2026-10-13, built in the sync
start route (threadpool). The stream plays each step for one heartbeat and
switches only at a heartbeat boundary, taken at the flow minimum of the
simulated waveform; `t` keeps increasing; after the final value the last
step is held until stop/disconnect. Pausing pauses the progression (the
schedule runs on stream time, which excludes pauses). The healthy reference
stays constant. ML is scored for every window on the step active at the
window's end. A stent without progression fields streams exactly as
described above.

Two blocks inside `comparison` carry it (nested there, so the frame's
top-level keys are unchanged):

```json
"progression": {
  "label": "Simulated progression (time-compressed, synthetic)",
  "effectiveness": 0.374, "residual_stenosis_pct": 50.1,
  "fraction_complete": 0.809, "active": true,
  "start_effectiveness": 0.9, "final_effectiveness": 0.25,
  "duration_s": 120.0, "shape": "sigmoid"
},
"trend": {
  "direction": "rising", "rate_per_s": 0.0829, "window_s": 10.0,
  "next_threshold": null, "seconds_to_next_threshold": null
}
```

- `progression` is `null` for a stent without a progression. `active` is
  `false` once the final value is reached. `summary` (above) then
  describes the step currently streamed, so lumen area, diameter and peaks
  update live.
- `trend` is on every frame (for every session): the slope of
  `pressure_drop_ratio` over the last 10 simulated seconds (`window_s` is
  shorter at the start; under one heartbeat of history it reports
  `stable`, 0). `direction` leaves `stable` for `rising`/`falling` when the
  rate goes beyond ±0.001 per s, and returns to `stable` only once it is
  back within ±0.0005 per s (hysteresis, so a rate hovering at the
  boundary does not flip the label). When rising and below the top threshold,
  `next_threshold` is the next threshold above the current ratio and
  `seconds_to_next_threshold` the straight-line time to reach it — a
  linear extrapolation with no validated predictive value; both are
  `null` otherwise.

**Client → server**, optional control messages (`extra="forbid"` — nothing
else is accepted):

```json
{ "action": "pause" }
{ "action": "resume" }
{ "action": "stop" }
```

**Close codes**: `4404` (unknown `session_id`), `4409` (session already
stopped). A normal close occurs when the session is stopped (WS `stop` or
REST). **A client disconnect stops the session immediately** — and, for a
monitoring-linked session, its `MonitoringSession` too — so no session
keeps running with no viewer; reconnecting afterwards gets `4409`.

**Persisted monitoring writes** (monitoring-linked sessions only) stay
bounded however long a session runs: at most one measurement row per
simulated second, a prediction row only when the class/confidence changes,
a `flow_state_severe` event only on a transition into `severe`, a
`comparison_status_changed` event only when the overall status level
changes (a session that starts deviating records one at start; a
progression records one per threshold crossing), and a `trend_warning`
event (severity `warning`) the first time `trend.seconds_to_next_threshold`
drops below 30 s — at most once per threshold per session.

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
| `reference` | Monitoring redesign: the same summary (`SessionMetrics`) for the session's healthy reference — same vessel, 0% stenosis, no stent — read from the reference run cached at session start; `scenario_id` is `{scenario_id}--healthy-reference` and its own `reference` is `null`. The dashboard shows patient, reference and difference side by side. |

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
| `POST /vessels/{id}/stents` | Record a stent (`model_name`, `effectiveness`, optional `location_frac`). Optional simulated progression (time-compressed, synthetic): `progression_final_effectiveness` (0–1, lower than `effectiveness`, which is then required), `progression_duration_s` (30–3600, required with it) and `progression_shape` (`linear` default, or `sigmoid`); otherwise 422. The response and `GET /vessels/{id}/state` stents carry the three fields (`null` when none). |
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
| `GET /monitoring/sessions/{id}/events` | Persisted event history: `flow_state_severe` (transition into the severe ML class) , `comparison_status_changed` (overall comparison status changed level; severity `info`/`warning`/`critical`) and `trend_warning` (linear estimate to the next threshold first under 30 s; once per threshold per session) |
| `GET /monitoring/patient-overview` | The dashboard's patient list: one row per patient with their most recent vessel (`vessel_id`, `vessel_name`, radius, length), latest lesion `lesion_severity_pct`, and latest deployed stent (`stent_model`, `stent_effectiveness`, `stent_deployment_state`; the latest stent of any state if none is deployed), `residual_stenosis_pct` (the narrowing left after the stent — the stenosis percentage monitoring will simulate, from the same clinical scenario configuration and the simulator's `apply_stent`; `null` when not monitorable), the shown stent's `progression_final_effectiveness`, `progression_duration_s` and `progression_shape` (`null` when it has none), `comparison_status` and `pressure_drop_ratio` (the physics comparison status Start Monitoring will show for the current configuration — patient and healthy reference run through the same `_run_scenario` path, compared on peak pressure drop; for a progressive stent, the status at the start; shown as a badge in the patient list; `null` when not monitorable), plus `monitorable` and a `not_monitorable_reason` when the patient has no vessel or no deployed stent. Read-only. |

**Errors**: `404` for any unknown id, or a `procedure_id`/`vessel_id` that
does not belong to the given `patient_id`; `409` for an invalid
`MonitoringSession` status transition (e.g. starting an already-`running`
session); `422` for `vessel_id` and `scenario_id` given together on create,
for a `lesions.length_mm` exceeding its vessel's `baseline_length_mm` (on
`POST /vessels/{id}/lesions` or, defensively, at start time), or for any
other request-body validation failure.

---

## Ward endpoints

The ward monitors every patient with a deployed stent at once, in one
simulated ward. Each patient's analysis runs through the same single-patient
session as the Patients view; the ward owns those sessions while it runs.
Every ward response carries the disclaimer `Simulated ward: synthetic
patients, simulated alarms, not a clinical alarm system.` The alarm and sound
rules are in `docs/limitations.md` (ward section).

### `POST /ward/start`

Starts one monitoring session per monitorable patient, through the same start
path as `POST /monitoring/sessions/{id}/start`. Returns `WardStatus`.

### `POST /ward/stop`

Stops every ward patient's session and clears the ward's alarms (reason
`ward stopped`). Returns `WardStatus`.

### `GET /ward/status`

`WardStatus`: `running`, `disclaimer`, `started_at`, `patient_count`, and
`viewers` (open ward stream connections).

### `GET /ward/snapshot`

`WardSnapshot`: `running`, `disclaimer`, `generated_at`, `patients`, and
`alarms`. Each patient carries `patient_id`, `name`, its two session ids,
`elapsed_s`, `status`, `pressure_drop_ratio`, `narrowing_pct`, `ml`, `trend`,
its current `alarm` (or null), and `ratio_history` (at most 60 points from the
last 60 s). `alarms` lists every active alarm, most severe first. Every value
is read from the patient's runner; the ward computes no physics.

### `POST /ward/alarms/{alarm_id}/acknowledge`

Marks an active alarm acknowledged and returns `{ "alarm": WardAlarmView }`.
An acknowledged alarm stays visible while its condition lasts. A repeat
acknowledge changes nothing. An unknown or already cleared id returns `404`.

### `WS /ward/stream`

Sends a `WardSnapshot` on connect and each time the ward changes (about 4 Hz
while it runs). Client messages are ignored. Each open connection counts as a
ward viewer; with no viewer for 60 s the ward stops itself. A single-patient
view attached to a ward session (`WS /simulation/{id}/stream`) does not count
as a ward viewer, and leaving that view never stops the ward's session.

**Alarm levels:** `warning` (deviating) and `critical` (significantly
deviating). A `WardAlarmView` has `id`, `patient_id`, `patient_name`, `level`,
`raised_at`, `cause`, `acknowledged`, `acknowledged_at`, `cleared_at`, and
`clear_reason`. Alarm events go to the monitoring events table as
`ward_alarm_raised`, `ward_alarm_acknowledged` and `ward_alarm_cleared`; a
cleared alarm is recorded with severity `info`.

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

`frontend/src/api/wardClient.ts` wraps the ward REST routes above, and
`frontend/src/hooks/useWardStream.ts` reads `WS /ward/stream`; both are used
by the ward view (`frontend/src/components/ward/WardView.tsx`). The TypeScript
ward types in `frontend/src/api/wardTypes.ts` are checked field by field
against the Pydantic schemas by `tests/backend/test_ward_schema_parity.py`.
