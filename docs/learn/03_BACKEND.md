# 03 · Backend

The backend is a Python **FastAPI** server. It runs the physics, publishes a live stream, decides alarms, serves history, and stores patient records in a local **SQLite** database. Everything it computes is either simulated or stored by the app. Nothing comes from a real device.

If you know Spring Boot: FastAPI plays the role of the controller layer, `services/` is the service layer, `schemas/` holds the DTOs (Pydantic models), and `core/` holds configuration and the database. Routes are declared with decorators like `@router.get(...)`, and WebSockets with `@router.websocket(...)`.

## 1. File-by-file tour

### `backend/app/` (the server)

| File | What it does and why it exists |
|---|---|
| `main.py` | Builds the FastAPI `app`. Sets CORS (only `http://localhost:5173` by default), mounts every router, and loads the ML model at startup. |
| `api/frontend.py` | Serves the production build of the frontend (`frontend/dist`) from the same port. Not used by the dev server that `start.bat` starts. |
| `api/health.py` | `GET /health`: liveness and whether the model is loaded. The launcher polls it. |
| `api/datasets.py` | `GET /datasets`: metadata about the dataset that the served model was trained on. |
| `api/ml.py` | `POST /ml/predict` (classify one feature window) and `GET /ml/models` (model versions). |
| `api/scenarios.py` | `GET /scenarios` and `GET /scenarios/{id}`: the preset scenario configs in `config/scenarios/`. |
| `api/simulation.py` | Simulation session routes: start, stop, the rolling `GET /simulation/{id}/history`, and the live WebSocket `WS /simulation/{id}/stream`. |
| `api/metrics.py` | `GET /metrics/{session_id}`: summary numbers for one session, shown in the Patients tab. |
| `api/patients.py`, `api/procedures.py`, `api/vessels.py` | Research-record CRUD: patients, procedures, vessels, lesions, stents. These hold the synthetic demo records. |
| `api/monitoring.py` | Monitoring sessions: create, start, stop, and the patient overview list used by the Patients tab. A monitoring session is the record that links a patient's vessel to a running simulation. |
| `api/ward.py` | Ward routes: start and stop the ward, snapshot, acknowledge and notify-doctor actions, and the `WS /ward/stream` summary stream. |
| `core/db.py` | Opens the SQLite database (`data/core/stentguard_core.sqlite3`) and creates the tables (see section 6). |
| `core/settings.py` | Reads `STENTGUARD_`-prefixed environment variables, such as the CORS origin and the log level. |
| `schemas/*.py` | Pydantic models that define request and response shapes. `simulation.py` defines the stream frame; `ward.py` the ward summary; `history.py` the history series. |
| `services/simulation_session.py` | The session store: creates and tracks simulation sessions. |
| `services/simulation_stream.py` | **The core of the live path.** One `SessionRunner` per session computes frames about 25 times a second, publishes them to subscribers, and keeps the rolling history and beat summaries. |
| `services/comparison.py` | Compares the patient with the healthy reference and sets the status (`within healthy range`, `deviating`, `significantly deviating`). It reads its thresholds from the config. |
| `services/alarm_thresholds.py` | Loads and validates `config/alarm_thresholds.json` once, at import. |
| `services/healthy_reference.py` | Builds the healthy reference configuration: same vessel, 0% narrowing, no stent. |
| `services/progression.py` | The synthetic stent-restenosis schedule for the progressive demo patients. |
| `services/clinical_scenario.py` | Turns a stored vessel, lesion and stent into a simulator configuration. |
| `services/ward.py` | The ward monitor and the **alarm engine** (section 4). |
| `services/ml_batch.py` | Scores several feature windows in one batch for the ward. |
| `services/inference.py` | The ML inference service: loads the model through `ml/` and answers predictions. |
| `services/patient_overview.py` | Builds the Patients-tab list: each patient's vessel, stent, narrowing after stent, and starting status. |
| `services/*_repository.py` | Thin SQLite access for patients, procedures, vessels, and monitoring. These are the only files that write SQL. |
| `services/dataset_info.py`, `scenario_registry.py`, `vessel_geometry_payload.py` | Dataset metadata, the scenario lookup, and the vessel shape sent to the diagram. |

### `simulation/stentguard_sim/` (the physics)

| File | What it does |
|---|---|
| `parameters.py` | `ScenarioParams`: every input with its default and validation. |
| `units.py` | The only place unit conversions happen (mm↔m, mmHg↔Pa, mL/s↔m³/s, bpm↔period). |
| `physics/geometry.py` | Effective radius and area (Equations 1 and 2 in `02_PHYSICS_AND_SIMULATION.md`). |
| `physics/resistance.py` | Poiseuille resistance and the extra resistance of the narrowing (Equations 3 and 4). |
| `physics/waveform.py` | The flow wave `Q(t)` (Equation 6). |
| `physics/stent.py` | The stent effect: residual narrowing from effectiveness (Equation 9). |
| `solver.py` | Builds the time series for one run. Despite its name, it has no numerical solver: every value is a formula. |
| `results.py` | The `SimulationResult` container and its summary metrics. |
| `scenarios/presets.py` | The named presets and the severity bins (`SEVERITY_CLASSES`). |
| `vessel_state.py`, `dense_vessel_state.py`, `stenosis_profile.py`, `vessel_geometry.py` | Derived geometry for the vessel diagram. |

### `ml/stentguard_ml/` (the classifier)

| File | What it does |
|---|---|
| `features/loader.py` | Loads the generated feature table and fixes the list of 17 model features (`MODEL_FEATURE_COLUMNS`). |
| `training/baseline.py`, `random_forest.py`, `gradient_boosting.py` | The three candidate models. The Random Forest is the one kept. |
| `training/model_selection.py` | Chooses the model on the **validation** set, then refits it on train plus validation and tests it once. |
| `persistence.py` | Saves and loads `models/<version>/model.joblib` plus `manifest.json`, and checks the dataset version on load. |
| `inference/` | The single-window inference API used by the backend service. |
| `evaluation/metrics.py`, `calibration.py`, `importance.py`, `plots.py` | Accuracy, F1, calibration curves, feature importance, and plots for the experiment record. |
| `experiment_record.py` | Writes the reproducible record of a training run (`experiments/`). |

### `datasets/stentguard_datasets/` (synthetic data)

| File | What it does |
|---|---|
| `sampling.py` | Draws synthetic patients: severity class, stenosis, heart rate, flow, amplitude, radius, and stent effectiveness. |
| `windowing.py` | Cuts each run into windows of two beats, after discarding two warm-up beats. |
| `features.py` | Computes the 17 features per window. |
| `splitting.py` | Splits by **case** (never by window) into 70/15/15 train, validation and test. |
| `schema.py`, `validation.py`, `manifest.py` | The column contract, leakage checks, and provenance records. |

## 2. The endpoints

Full list from the app's own OpenAPI document (`app.openapi()`), plus the two WebSockets. Every path has the prefix shown; there is no `/api` prefix.

| Method | Path | Request | Response (summary) | Which screen uses it |
|---|---|---|---|---|
| GET | `/health` | none | status, model loaded | Patients tab footer ("Backend online, model loaded") |
| GET | `/datasets` | none | dataset version, seed, sizes | Patients tab footer ("Dataset 0.1.0") |
| GET | `/ml/models` | none | model versions and manifests | Patients tab footer ("Model random_forest_v1") |
| POST | `/ml/predict` | one feature window | flow state and confidence | Not used by the UI; the stream scores windows itself. A direct API check. |
| GET | `/scenarios`, `/scenarios/{id}` | none | preset scenario configs | Not used by the current UI (the patient-first flow replaced presets). |
| GET | `/monitoring/patient-overview` | none | one row per patient: vessel, stent, narrowing after stent, starting status | Patients tab list (`PatientList`) |
| POST | `/monitoring/sessions` | creation request (see `frontend/src/api/coreClient.ts`) | a monitoring session (status `created`) | Patients tab, when a card is opened (`SimulationPanel.tsx`) |
| POST | `/monitoring/sessions/{id}/start` | none | session `running`, with the linked simulation session id and stream URL | Patients tab, starts monitoring |
| POST | `/monitoring/sessions/{id}/stop` | none | session `stopped` | Patients tab, Stop or "All patients" |
| GET | `/monitoring/sessions/{id}` | none | one session | Not determined from code |
| GET | `/monitoring/sessions/by-simulation/{sim_id}` | none | the clinical context of a live simulation | Not determined from code (no caller found in the components checked) |
| GET | `/monitoring/sessions/{id}/events` | none | event history (alarms, status changes) | Patients tab event timeline (`EventTimeline`) |
| GET | `/monitoring/sessions/{id}/measurements`, `/measurements/recent` | optional `limit` | stored measurements | Not used by the current UI. |
| GET | `/monitoring/sessions/{id}/predictions` | none | stored ML predictions | Not used by the current UI. |
| GET | `/patients`, `/patients/{id}`, `/patients/{id}/procedures`, `/patients/{id}/monitoring-sessions` | none | patient and related records | Not determined from code (the seeded records are shown in the Patients tab's clinical status) |
| POST | `/patients`, `/procedures`, `/vessels`, `/vessels/{id}/lesions`, `/vessels/{id}/stents` | record fields | created record | Not used by the UI; records are seeded by the script. |
| GET | `/procedures/{id}`, `/procedures/{id}/vessels`, `/vessels/{id}`, `/vessels/{id}/state` | none | records and the current geometry | Patients tab vessel card (`VesselSummary`), via `/vessels/{id}/state` |
| GET | `/metrics/{session_id}` | none | derived session metrics | Patients tab metrics table, via the metrics hook |
| POST | `/simulation/start` | a scenario id | a new simulation session | **Not called by the frontend.** Monitoring starts simulations server-side. |
| POST | `/simulation/{id}/stop` | none | stopped | Patients tab, when stopping a session |
| GET | `/simulation/{id}/history` | optional `window_s`, `max_points` | 30 minutes of samples and beats | Ward detail view (`usePatientSeries`) |
| WS | `/simulation/{id}/stream` | none (server pushes) | a `StreamFrame` about 25 times a second | Patients tab analysis and ward detail view |
| POST | `/ward/start`, `/ward/stop` | none | ward status | Ward tab buttons |
| GET | `/ward/status`, `/ward/snapshot` | none | status or a full summary | Not determined from code (the stream is the path the Ward tab uses) |
| WS | `/ward/stream` | none (server pushes) | the ward summary about 4 times a second | Ward tab (`useWardStream`) |
| POST | `/ward/alarms/{id}/acknowledge` | none | the updated alarm | Ward tab alarm bar, banner, log; detail view |
| POST | `/ward/alarms/{id}/notify-doctor` | none | the alarm with `doctor_notified_at` set | Ward banner, detail header |

Error responses for each route are not summarised here (Not determined from code); read the route in `backend/app/api/` for details.

## 3. The WebSocket stream: every field of a frame

`WS /simulation/{id}/stream` pushes one JSON object per frame, about 25 times a second per session. The fields are defined in `backend/app/schemas/simulation.py` (`StreamFrame`) and filled in by `services/simulation_stream.py`.

| Field | Type | Meaning |
|---|---|---|
| `t` | number | Simulated seconds since the session started. |
| `published_at` | ISO string | The backend's publish time for this frame. Live points, history and alarms all use this clock. |
| `pressure` | `{proximal, distal}` mmHg | Inlet pressure (varies with the beat) and outlet pressure (the fixed 60 mmHg reference). |
| `flow` | `{proximal, distal}` mL/s | Flow. The model has no branching, so distal equals proximal. |
| `geometry` | `{baseline_radius_mm, effective_radius_mm, vessel_length_mm, stenosis_length_mm}` | The vessel's shape values. |
| `vessel_geometry` | object or null | The drawable vessel shape for the diagram, computed once per connection. |
| `velocity` | `{baseline_m_s, stenosis_m_s}` | Mean velocity in the healthy segment and at the narrowing. |
| `reference` | object or null | The healthy reference at the same `t`: its own `label` ("Healthy reference (simulated)"), `pressure`, `flow`, `velocity`, `geometry`, `vessel_geometry`. |
| `comparison` | object or null | Patient against reference (below). Null exactly when `reference` is null. |
| `ml_prediction` | `{flow_state, confidence, disclaimer}` or null | The latest classifier answer. Null until the first complete window exists. |
| `ml_available` | boolean | False if the inference subsystem itself failed. Distinguishes "not yet" from "broken". |
| `ml_window_index` | integer or null | Which feature window the prediction was scored on. |
| `beat` | object or null | The most recently completed cardiac cycle: index, mean, min and max of each quantity. |

The `comparison` block (`ComparisonFrame`):

| Field | Meaning |
|---|---|
| `patient_pressure_drop_mmhg`, `reference_pressure_drop_mmhg` | Total pressure drop across each vessel at this moment. |
| `pressure_drop_ratio` | Patient drop divided by reference drop. The headline number. |
| `status` | `within healthy range`, `deviating`, or `significantly deviating`. |
| `pressure_difference_mmhg`, `pressure_difference_pct`, `pressure_drop_difference_mmhg` | Differences, patient minus reference. |
| `flow_difference_ml_s`, `flow_difference_pct` | Flow differences. Always zero in this model, because the flow is the same input for both. |
| `stenosis_velocity_difference_m_s`, `stenosis_velocity_ratio` | Velocity at the narrowing, compared. |
| `ml_flow_state`, `ml_confidence` | The classifier's class and confidence. |
| `ml_agrees_with_status` | True or false when both are known: whether the class and the status fall in the same band. Null before the first prediction. |
| `summary` | Session-level values: narrowing, lumen areas, peak drops, peak velocities, resistance ratio, and the thresholds. |
| `progression` | The synthetic progression state (for progressive patients), or null. |
| `trend` | The direction of the ratio over the last 10 s, and the linear estimate of when it reaches the next threshold. |

## 4. The ward, the alarm engine and the thresholds

### The ward service

`services/ward.py` owns the ward. Starting the ward creates one monitoring session per patient that has a deployed stent, through the same start path as the single-patient view, and marks each session's runner as `ward_owned`. A tick runs every `WARD_TICK_S = 0.25` seconds. Each tick reads each runner's latest frame, feeds the status to the alarm engine, updates a 60-second ratio history for the sparkline, and builds a snapshot. The snapshot is sent on `WS /ward/stream`.

If no viewer is connected for `WARD_IDLE_TIMEOUT_S = 60` seconds, the ward stops itself.

### The thresholds: one file

`config/alarm_thresholds.json` holds the single source of the numbers:

```json
{
  "warning_deviation_pct": 8,
  "critical_deviation_pct": 225,
  "warning_narrowing_pct": 10,
  "critical_narrowing_pct": 50,
  "clear_after_s": 10
}
```

`services/alarm_thresholds.py` loads and validates this file once at import. Critical must be above warning, and the hold must not be negative. Both `comparison.py` (the status) and the alarm engine read it, so they cannot disagree. The narrowing numbers are for labels only. The values are synthetic and not clinically validated (see `02_PHYSICS_AND_SIMULATION.md`, "Why +8% is about 10% narrowing").

### The alarm engine

`AlarmEngine` in `services/ward.py` keeps, per patient, at most one active alarm, plus the last status it saw. These rules come from its docstring:

- A status of `deviating` raises a **warning**. `significantly deviating` raises a **critical** alarm.
- A patient already in one of those states when the ward starts gets an alarm immediately, with the cause "at ward start".
- **Escalation** (warning to critical) acts at once. The old alarm is cleared with reason `escalated`, and a new one is raised. This happens even if the warning was acknowledged.
- **Improvement** (critical to warning, or warning to healthy) must **hold** before it takes effect (next section).
- Returning to the healthy range clears the alarm with reason `returned to healthy range`.
- An acknowledged alarm stays on screen while its condition lasts. Acknowledging only stops the sound.
- A doctor can be notified about an active alarm. Nothing is sent; the time is recorded.

### Hysteresis, with a timeline

**Problem:** a patient hovering just above and below a threshold would make the alarm flicker on and off. **Fix:** an *improvement* must be sustained for `clear_after_s = 10` simulated seconds before it counts. Escalation is never delayed.

Here is one patient, in simulated seconds, with the engine's behaviour at each step:

| t (s) | Status reported | What the engine does |
|---|---|---|
| 0 | deviating | Raises a **warning** (already deviating at start). |
| 20 | significantly deviating | Worse, so it acts at once: clears the warning (`escalated`) and raises a **critical**. |
| 30 | deviating | Improvement. Starts a hold at 30 s. Alarm still critical. |
| 35 | significantly deviating | Worse again. The hold is forgotten. Still critical. |
| 40 | deviating | New hold starts at 40 s. |
| 50 | deviating | Held 10 s. Clears the **critical** (`improved`) and raises a **warning** (`from significantly deviating to deviating`). |
| 60 | within healthy range | Improvement. Hold starts at 60 s. Still a warning. |
| 65 | deviating | Worse than healthy, so the hold is forgotten. Still a warning. |
| 70 | within healthy range | New hold starts at 70 s. |
| 80 | within healthy range | Held 10 s. Clears the warning (`returned to healthy range`). |

The effect is that a flicker around a threshold never produces a stream of raise-and-clear events. The code path is `AlarmEngine.update` and `_apply` in `services/ward.py`. The unit tests in `tests/backend/test_ward_alarms.py` cover these cases.

### The alarm log

Raises, escalations and clears are kept as alarm records (`WardAlarmView`). Acknowledgements and doctor notifications are emitted as events and set fields on the same record. Each record has: id, patient, level (`warning` or `critical`), cause, the metric (`Pressure drop vs healthy reference`), the value in percent at the time it was raised, `acknowledged_at`, `doctor_notified_at`, `cleared_at`, and `clear_reason`. The log keeps the newest **200** entries of the run (`WARD_LOG_MAX_ENTRIES`), newest first, and is part of the ward snapshot. Its rows show one of three statuses: **Active**, **Acknowledged**, or **Resolved**. The frontend derives these from the fields (`alarms/alarmRules.ts`, `alarmStatusOf`). The log lives in memory, so restarting the backend clears it.

## 5. The history buffer

The detail view needs the past, so each session keeps history on the server (`simulation_stream.py`). Three resolutions:

| Series | Resolution | Kept for | Why |
|---|---|---|---|
| **Samples** | one per 0.25 s (about 4 per second), taken from the frames | the newest **300 s** (`HISTORY_FULL_RES_S`) | Full detail for the moment. |
| **Coarse points** | one per simulated second, averaged from the samples | up to **1800 s** (`HISTORY_WINDOW_S`) | **Downsampling.** Older samples are folded into one point per second, so memory stays bounded. |
| **Beats** | one per cardiac cycle: mean, min and max of each quantity | up to **1800 s** | A cardiac cycle is the natural unit of a pulse. Plotting per-beat means with a min-max band shows the pulse without the noise of raw sampling. |

A coarse point takes its simulated time and its publish time from its **first** sample, so the two describe the same moment. The alarm markers depend on that pairing.

`GET /simulation/{id}/history?window_s=&max_points=` returns the samples and the beats inside the window, oldest first. If there are more points than `max_points`, it thins them by taking every n-th point, and always keeps the newest. The frontend merges this with the live frames as they arrive (`detail/usePatientSeries.ts`), and caps its own list at 7,200 samples and 3,600 beats.

## 6. The database

SQLite, in `data/core/stentguard_core.sqlite3`. Tables created by `core/db.py`:

| Table | Holds |
|---|---|
| `patients` | Research-record patients (label, notes). The demo patients carry the marker `stentguard-demo-seed`. |
| `procedures` | A procedure for a patient (type PCI, target vessel LAD, date, status). |
| `vessels` | A vessel of a patient's procedure, with baseline radius and length. |
| `lesions` | Narrowing on a vessel: severity percent and length. |
| `stents` | A stent on a vessel: model name, effectiveness, and an optional progression (final effectiveness, duration, shape). |
| `monitoring_sessions` | A monitoring run, linked to a vessel and to its simulation session. Status `created`, `running`, or `stopped`. |
| `measurements` | Stored measurements of a monitoring session. |
| `predictions` | Stored ML predictions for a monitoring session. |
| `events` | The event log for monitoring, with event types such as the ward alarm events (`ward_alarm_raised`, `ward_alarm_acknowledged`, `ward_alarm_cleared`, `ward_doctor_notified`). |

The ward's **live** data (frames, history, alarms) is held in memory. Only monitoring records are written to the database.

### The seed script

`scripts/seed_demo_patients.py` creates the seven demonstration patients (A to G), each with one vessel, one 80% lesion, and one stent. It is idempotent: a patient is created only if no patient with that label and marker exists. Stent values are updated in place if the script's table changed. Flags: `--reset` removes only the seeded patients; `--clean-history` clears monitoring history and keeps the patients; `--db` points at another file. The clean-history step first writes a backup to `backups/` at the repository root.

`start.bat` runs the seed only when `scripts/count_patients.py` reports zero patients, so a restart does not add duplicates.

## 7. The ML service

`services/inference.py` loads the model through `ml/stentguard_ml/persistence.py`, which reads `models/random_forest_v1/model.joblib` and `manifest.json`. The load checks the manifest's dataset version against `PRODUCTION_DATASET_VERSION = "0.1.0"`. On a mismatch the load fails, the startup function returns the reason instead of raising, and `/health` reports the model as not loaded. The simulation stream gets its predictions through the inference service. Batched ward scoring goes through `services/ml_batch.py`.

## 8. The launcher, step by step

`start.bat` (Windows; a `start.sh` also exists, and this guide does not cover it). It works from the repository root whatever directory it was started from.

1. **Python.** Hashes `requirements-lock.txt`. If `.venv` exists and its marker matches the hash, skip. Otherwise find Python 3.11 through the `py -3.11` launcher, create `.venv`, and install the pinned packages. The script prints `[FAILED]` if no Python 3.11 is found. The marker file `.venv\.stentguard-installed` records the hash.
2. **Frontend packages.** If `frontend\node_modules` is missing, run `npm ci` (if a lock file exists) or `npm install`.
3. **Trained model.** If `models\random_forest_v1\model.joblib` is missing, generate the dataset (`scripts.generate_dataset`, size medium, seed 20260823) and train (`scripts.train_baseline`).
4. **Demo patients.** Count the patients with `scripts/count_patients.py`. If zero, run the seed script. Otherwise print how many exist.
5. **Start.** Open two minimised windows: the backend (`uvicorn backend.app.main:app` on port 8000) and the frontend (`npm run dev` on port 5173). Poll `http://localhost:8000/health` and `http://localhost:5173/` for up to 90 attempts, each probe allowing 10 seconds for an answer (the first backend response can take about two seconds). When both answer, open http://localhost:5173 in the browser. Wait for a key press, then leave the windows running.

Failures print a `[FAILED]` line that says which step failed and where to look.

## 9. Where to look when something breaks

| Symptom | First place to look |
|---|---|
| Launcher says the backend did not answer | The "StentGuard backend" window. |
| `/health` shows the model is not loaded | `models/random_forest_v1/` is missing, or its manifest does not match. |
| Frontend shows "Cannot reach the ward" | The backend is not running on port 8000. |
| Alarms look wrong | `config/alarm_thresholds.json`, then `services/ward.py` (`AlarmEngine`). |
| A chart is missing a point | `GET /simulation/{id}/history`, then `simulation_stream.py` (`_record_frame`). |
| A demo patient is missing | The seed script was not run; `scripts/count_patients.py` returns zero. |
