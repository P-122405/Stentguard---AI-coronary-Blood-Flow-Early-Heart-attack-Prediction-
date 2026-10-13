# Chapter 4 — System Design

This chapter describes how the system is organised. Section 4.1 gives the layers and the rules that decide which part of the code may depend on which. Section 4.2 describes each package. Section 4.3 follows one monitoring session from patient selection to the frames on screen. Sections 4.4 to 4.6 describe the database, the interface between backend and frontend, and the user interface.

## 4.1 System architecture

Fig. 4.1 shows the system at the highest level: a browser dashboard, a backend service, the simulator and classifier that the backend calls as libraries, and the storage they use. Fig. 4.2 shows the same system at module level, as built.

![Fig. 4.1](../figures/stentguard-architecture.png)

*Fig. 4.1 High-level system architecture.*

![Fig. 4.2](../figures/architecture_detailed.png)

*Fig. 4.2 As-built architecture at module level. Each box is a module in the repository.*

The system has five layers: simulation, dataset, machine learning, backend and frontend. The simulation layer turns a scenario into a trajectory of pressure, flow and velocity. The dataset layer turns trajectories into labelled feature windows and a split of the cases. The machine-learning layer trains, selects and serves the classifier. The backend exposes these layers through REST and one WebSocket endpoint, and the frontend displays what the backend returns. Reproducibility, through committed experiment records, and the non-clinical framing sit beside these layers.

Four rules decide which code may depend on which, and each was chosen for a reason.

**The simulation package does not contain HTTP code.** The simulator is a set of pure functions from a scenario to a trajectory. The same functions produce the training rows offline and the live frames online. Keeping the web framework out means they can be tested as ordinary Python, and it guarantees one simulator code path: stenting is a different parameter to the same function, not a second implementation. A mechanical check confirms that the simulation, dataset and machine-learning packages do not import the web framework or the backend; the only mentions are in documentation strings.

**The backend contains no physics or machine-learning computation.** The backend orchestrates. It loads scenarios, runs the simulator, caches results, computes the comparison arithmetic on values that the simulator has already produced, and calls the classifier on feature windows. A search of the backend for the resistance and flow formulas finds none. The reason is that the physics then lives in one place that can be tested without a server, and that a change to the model does not require a change to the API.

**The frontend contains no physics and no machine learning.** Every number the dashboard shows comes from the backend's response. The reason is the same as for the backend: the values a user sees are the values that the tests verify, with no second implementation in the browser that could drift from them.

**Each package depends only on the packages below it.** The simulation package depends on nothing in the project. The dataset package uses the simulator as a library, and the machine-learning package uses both. The backend uses all three. The frontend uses only the backend's interface. This keeps the dependency graph acyclic and lets each lower layer be replaced or tested in isolation.

Communication follows the same logic. REST carries everything except the live simulation stream, which is a single WebSocket endpoint. The frontend talks only to the backend, never to the simulator, the classifier or the files on disk.

## 4.2 Module design

Table 4.1 lists the main modules of each package. Each subsection below gives the package's responsibility and what it deliberately does not do.

*Table 4.1 Main modules of each package.*

| Package | Main modules | Responsibility |
|---|---|---|
| Simulation | Parameters and units; physics (geometry, resistance, waveform, stent effect); solver; results; scenario presets; validation predicates | Pure physics from scenario to trajectory |
| Datasets | Sampling; windowing; feature extraction; splitting; manifest; column schema; validation | Feature windows, labels and a case-grouped split |
| Machine learning | Feature loader; three candidate trainers; model selection; metrics, importance and calibration; persistence; experiment record | Fit, select, evaluate and store the classifier; serve predictions |
| Backend | API routers (10 modules); request and response schemas; services (simulation session store, stream, healthy reference, comparison, progression, inference, repositories, patient overview, scenario registry); core (database, settings) | Orchestration behind REST and WebSocket |
| Frontend | Components (patient list, analysis view, vessel canvas, comparison, metrics, alerts, forms); hooks; typed API client | Presentation and user input |

### 4.2.1 Simulation package

The simulation package takes a validated scenario and returns a complete trajectory: pressure, flow, velocity and the resistances used to produce them, on a fixed time grid. Its internal physics uses SI units, and a single set of conversion functions is the only place where clinical units are converted (Section 5.1). It does not handle HTTP, does not read or write files, does not know about patients or datasets, and does not use machine learning. Its validation predicates reject invalid inputs with a clear message rather than returning values that are not finite.

### 4.2.2 Dataset package

The dataset package samples scenarios with a seeded generator, removes the warm-up cycles from each trajectory, slides fixed-length windows over the remainder, computes the feature statistics for each window, and assigns each case to a split. It reuses the simulator's severity classes and stent transform rather than copying them, so that the labelling convention cannot drift from the simulator's. It does not reimplement any physics and does not train a model. It performs no filesystem access; the function that writes the generated files lives in the command-line script that drives the pipeline.

### 4.2.3 Machine-learning package

The machine-learning package holds the feature schema used by the model, the three candidate trainers, the selection procedure, the evaluation code, the model artifact and the experiment record. Selection reads only the validation split and the test split is read once, after the winner is fixed (Section 5.3). The inference path only loads the frozen model and calls its prediction method; nothing in the serving path fits or retrains a model. The package has no HTTP code. The backend calls it through a single service object.

### 4.2.4 Backend package

The backend package holds the routers, the request and response schemas, the services and the database connection. Routers validate requests and map domain errors to HTTP status codes. Services hold the logic of each concern: the in-memory simulation session store, the stream, the healthy reference, the comparison, the progression plan, the inference service, the repositories that talk to the database and the patient overview. The backend follows a convention for process-wide objects: each one has a `get` accessor that creates it once and a `reset` function that tests use to clear it. The objects that follow this pattern are the database connection, the inference service, the scenario registry, the settings and the session store. Domain errors are subclasses of `ValueError` or `KeyError`, and the routers translate them: an unknown identifier becomes a 404 response and a configuration error becomes a 422 response.

The backend does not decide what the physics or the classifier should be. It does not hold a copy of any trajectory in the database, and it does not compute anything that the stream could not reproduce from the cached simulation.

### 4.2.5 Frontend package

The frontend package contains the presentation components, the hooks that hold session state and the typed client for the REST interface. It does not compute physics or classify anything. It deliberately has no charting library and no state-management library (Section 4.6). It is the only package with a user interface, and its top-level layout shows the non-clinical disclaimer banner on every screen.

## 4.3 Data flow

Fig. 4.3 shows the flow of data for one monitoring session, from the moment a user selects a patient to the moment a frame reaches the screen and a row reaches the database. The numbered list below gives the same sequence in order.

![Fig. 4.3](../figures/data_flow_monitoring.png)

*Fig. 4.3 Data flow of one monitoring session.*

1. The browser requests the patient overview. The backend returns one entry per patient, with the vessel, lesion, stent, narrowing after the stent and the starting status, and the browser renders one card for each.
2. The user selects a card. The backend reads the patient's vessel, its latest lesion and its deployed stent from the database and builds a scenario configuration from them.
3. The browser creates a monitoring session and starts it. The monitoring session is stored with status *created* and then moved to *running*.
4. Starting the monitoring session starts a simulation session. The simulator runs the patient's configuration, which for a stented vessel is the post-stent run, and the healthy reference, which is the same vessel with 0 % stenosis and no stent. Both runs are computed on the same time grid. If the stent has a simulated progression, the progression plan runs one simulation per heartbeat as well; for the five demonstration patients the plan for Patient E has 152 steps.
5. The backend keeps the complete results in the in-memory simulation session store. The monitoring session records the identifier of that simulation session, and the start response returns the WebSocket address for the stream.
6. The browser opens the WebSocket.
7. At 25 times per second the stream service maps the elapsed time to one sample of the cached trajectory, or to the current progression step, and builds a frame. The frame carries the patient's readings, the healthy reference at the same instant, the comparison of the two with its status, the trend of the ratio over the last 10 s, and the classifier's output. The classifier is run once for each newly completed two-heartbeat window, in a worker thread, so that scoring does not hold up the frames.
8. For a monitored session, the stream writes to the database as well. It writes at most one measurement row for each simulated second, writes a prediction row only when the predicted class or its confidence changes, and writes an event when the status changes, when the trend estimate first falls below 30 s, and each time the classifier enters the severe class.
9. The browser renders each frame. The vessel canvas draws both vessels on one scale, the metrics panel updates its charts, the comparison panel shows the status and the trend, and the alert banner appears once for each change of status.
10. The session ends when the user stops it, through the REST endpoint or the WebSocket, or when the connection is lost. Any of these stops the simulation session, and the monitoring session receives an end time.

The design point of this flow is that the monitoring tables store a pointer, not a copy. The monitoring session holds the identifier of the simulation session, and the trajectory stays in the simulation session. The measurement rows hold only sampled values. Copying the trajectory into the database would duplicate about 1,000 samples per channel for each run, and a continuous session would keep adding to that copy. The pointer keeps the monitoring record small and makes the live stream and the record refer to the same source. The cost is that the pointer is only valid while the backend is running, because the simulation session lives in memory (Section 9.1).

## 4.4 Database design

The database is a single SQLite file, accessed through the standard library without an object-relational mapper. It holds nine tables, listed in Table 4.2 with their key columns and purpose.

*Table 4.2 Database tables, key columns and purpose.*

| Table | Key columns | Purpose |
|---|---|---|
| `patients` | patient_id, label, age_years, sex, notes | Synthetic patient records |
| `procedures` | procedure_id, patient_id, procedure_type, performed_at, target_vessel, status | A procedure performed on a patient |
| `vessels` | vessel_id, patient_id, procedure_id, name, baseline_radius_mm, baseline_length_mm | The vessel segment that is simulated |
| `lesions` | lesion_id, vessel_id, location_frac, severity_pct, length_mm | A narrowing on a vessel |
| `stents` | stent_id, vessel_id, model_name, deployment_state, effectiveness, progression_final_effectiveness, progression_duration_s, progression_shape | A stent on a vessel, with an optional simulated progression |
| `monitoring_sessions` | session_id, patient_id, procedure_id, vessel_id, simulation_session_id, scenario_id, status, started_at, ended_at | One monitoring run, linked to a simulation session |
| `measurements` | measurement_id, session_id, recorded_at, sim_time_s, pressure_mmhg, flow_ml_s | Sampled readings for a monitoring run |
| `predictions` | prediction_id, session_id, recorded_at, flow_state, confidence, model_version, disclaimer | Classifier output when it changes |
| `events` | event_id, session_id, recorded_at, event_type, severity, message, resolved | Status changes, trend warnings and severe classifications |

The relationships are as follows. A patient has many procedures and many vessels. A procedure may have many vessels, but a vessel's procedure is optional. A vessel has many lesions and many stents. A patient has many monitoring sessions. A monitoring session refers optionally to a procedure and a vessel, and to the simulation session that it monitors through the identifier in its own row. That identifier is not a foreign key, because simulation sessions are not stored in the database. Each monitoring session has many measurements, predictions and events. Foreign keys are enforced by the connection.

The write rules limit how much is stored. Measurement rows are written at most once per simulated second, using the trajectory's own time, so the rate does not depend on how fast the playback runs. Prediction rows are written only when the class or the confidence changes, which for a steady vessel means very few rows. Three event types are written. A status change is recorded each time the comparison status changes. A trend warning is recorded the first time the estimate of the time to the next threshold falls below 30 s, and at most once for each threshold. A severe-classification event is recorded once for each transition into the severe class. The frames themselves, at 25 per second, are not stored. Two browser-side buffers are bounded as well: the session trace keeps at most 400 points and the metrics history at most 600.

Two columns are reserved but not filled by the stream. The measurement table has a velocity column and a geometry column, and the stream writes null in both. The stream's own documentation gives the reason for the geometry column: the vessel shape does not change over a trajectory, so repeating it in every row would only duplicate a value that is already available.

The schema is created by plain statements that run every time the database is opened. New tables use `CREATE TABLE IF NOT EXISTS`. Columns added after the first release are added with `ALTER TABLE`, and only if `PRAGMA table_info` shows that the column is missing. For one local file this avoids the dependency and versioning scheme of a migration tool.

## 4.5 API design

The backend exposes 33 routes: 32 HTTP operations and one WebSocket endpoint. Table 4.3 lists them grouped by resource, with the method, the path and the purpose. The full request and response bodies are given in Appendix A.

*Table 4.3 API routes grouped by resource (method, path, purpose).*

| Resource | Method | Path | Purpose |
|---|---|---|---|
| Health and scenarios | GET | `/health` | Liveness and readiness |
| | GET | `/scenarios` | List the scenario configurations |
| | GET | `/scenarios/{scenario_id}` | Full configuration of one scenario |
| Simulation | POST | `/simulation/start` | Run a scenario and open a session |
| | POST | `/simulation/{session_id}/stop` | Stop a session |
| | WS | `/simulation/{session_id}/stream` | Continuous frames, with pause, resume and stop |
| Metrics | GET | `/metrics/{session_id}` | Summary metrics for a session |
| Classifier and datasets | POST | `/ml/predict` | Classify one feature window |
| | GET | `/ml/models` | Report the served model |
| | GET | `/datasets` | Report the dataset the model was trained on |
| Patients | GET | `/patients` | List patients |
| | POST | `/patients` | Create a patient |
| | GET | `/patients/{patient_id}` | Retrieve one patient |
| Procedures | POST | `/procedures` | Create a procedure |
| | GET | `/procedures/{procedure_id}` | Retrieve one procedure |
| | GET | `/patients/{patient_id}/procedures` | List a patient's procedures |
| Vessels | POST | `/vessels` | Create a vessel |
| | GET | `/vessels/{vessel_id}` | Retrieve one vessel |
| | GET | `/vessels/{vessel_id}/state` | Geometry with its lesions and stents |
| | POST | `/vessels/{vessel_id}/lesions` | Add a lesion |
| | POST | `/vessels/{vessel_id}/stents` | Add a stent |
| | GET | `/procedures/{procedure_id}/vessels` | List a procedure's vessels |
| Monitoring | GET | `/monitoring/patient-overview` | Patient list for the dashboard |
| | POST | `/monitoring/sessions` | Create a monitoring session |
| | GET | `/monitoring/sessions/{session_id}` | Retrieve one monitoring session |
| | GET | `/patients/{patient_id}/monitoring-sessions` | List a patient's monitoring sessions |
| | GET | `/monitoring/sessions/by-simulation/{simulation_session_id}` | Find the clinical context of a simulation session |
| | POST | `/monitoring/sessions/{session_id}/start` | Start a monitoring session |
| | POST | `/monitoring/sessions/{session_id}/stop` | Stop a monitoring session |
| | GET | `/monitoring/sessions/{session_id}/measurements` | All measurements of a session |
| | GET | `/monitoring/sessions/{session_id}/measurements/recent` | The most recent measurements |
| | GET | `/monitoring/sessions/{session_id}/predictions` | Prediction history |
| | GET | `/monitoring/sessions/{session_id}/events` | Event history |

The stream protocol is simple. After the WebSocket is open, the client may send three control messages: `pause`, `resume` and `stop`. Any other message, including one with unknown fields, is ignored, and the stream continues. The server sends one StreamFrame for each tick. A `stop` message ends the session at once. Closing the connection also ends the session.

Two close codes are application-defined. Code 4404 is sent when the session identifier is unknown, and code 4409 when the session has already been stopped, which includes a reconnection after a stop. Both are sent after the connection is accepted, so that the client receives the code rather than a bare refusal. Any other close is an ordinary close.

Table 4.4 lists the fields of a StreamFrame. The patient's readings are not wrapped in a separate block: they are the top-level pressure, flow, velocity, geometry and vessel-geometry fields. The healthy reference is the `reference` block. The progression and the trend are nested inside the `comparison` block, and they are present only when the session has the relevant feature.

*Table 4.4 StreamFrame fields, grouped by block.*

| Field | Type or unit | Content |
|---|---|---|
| `t` | s | Simulated time of the frame; increases monotonically across loops |
| `pressure` | mmHg; `proximal`, `distal` | Patient inlet pressure; `distal` is the fixed reference pressure |
| `flow` | mL/s; `proximal`, `distal` | Flow through the segment; both ends are equal in this model |
| `velocity` | m/s; `baseline_m_s`, `stenosis_m_s` | Velocity in the healthy and narrowed cross-sections |
| `geometry` | mm | Baseline and effective radius, vessel length and lesion length |
| `vessel_geometry` | — | Points used to draw the vessel outline |
| `ml_prediction` | `flow_state`, `confidence`, `disclaimer` | Latest classifier output; null before the first window is complete |
| `ml_available`, `ml_window_index` | boolean, integer | Whether the classifier is available, and which window produced the prediction |
| `reference` | `label`, `pressure`, `flow`, `velocity`, `geometry`, `vessel_geometry` | The healthy reference at the same `t` |
| `comparison` | ratio; status | Patient-to-reference pressure-drop ratio, status band and difference values |
| `comparison.summary` | mm, mm², m/s | Per-session values for the comparison panel, including the peak pressure-drop ratio |
| `comparison.progression` | `label`, `effectiveness`, `residual_stenosis_pct`, `fraction_complete`, `active` | Present only in a session with a simulated progression |
| `comparison.trend` | `direction`, `rate_per_s`, `window_s`, `next_threshold`, `seconds_to_next_threshold` | Trend of the ratio over the last 10 s |

Domain errors are mapped to HTTP status codes in the same way as in the backend package: an unknown identifier returns 404, a configuration error returns 422, and a request that does not match the schema is rejected by the validation layer.

## 4.6 Frontend design

The dashboard has two views. The patient list view shows one card for each patient, with the status badge and the narrowing after the stent, and a collapsed form for adding a patient. Clicking a card opens that patient's analysis view, which runs the monitor. The back button stops a running analysis before it returns to the list, so that no session is left running with no one watching it.

Fig. 4.4 shows the add-patient panel opened on the dashboard, with its first fields: a selector for an existing patient and a field for the label of a new patient.

![Fig. 4.4](../figures/fig_08_add_patient_form.png)

*Fig. 4.4 Add-patient panel, opened, showing the patient selector and the new-patient label field.*

The component tree is as follows, with indentation showing containment.

- App
  - StatusOverview
  - DisclaimerBanner
  - SimulationPanel
    - Patient list view
      - PatientList
      - ClinicalContextPanel (add patient, collapsed)
    - Analysis view
      - AlertBanner
      - VesselCanvas (stented patient) and LiveReadings (patient)
      - VesselCanvas (healthy reference) and LiveReadings (reference)
      - ComparisonPanel
      - MLPredictionPanel
      - MetricsPanel
      - PatientHeader, ProcedureSummary, VesselSummary, MonitoringSessionSummary
      - EventTimeline

Four hooks hold the state, each with one responsibility. `useSimulation` is the session state machine: it combines the REST start and stop calls with the stream. `useSimulationStream` manages the WebSocket. It checks each message against the shape of a StreamFrame, drops malformed messages, and ignores late events from closed sockets. It does not reconnect automatically, because a retry could open duplicate sockets for one session. `useSessionTrace` keeps the whole-session trace, bounded at 400 points, and records every change of status, so the alert banner and the chart markers always agree. `useMetricsHistory` accumulates the current session's frames, up to 600 points, and fetches the session's metrics once.

The dashboard uses no charting library. The charts are drawn as inline SVG from the trace. The charts are few and simple, consisting of lines, threshold markers and status markers, and drawing them directly keeps the status markers and the axis breaks under the project's control. The dashboard uses no state-management library either. Its state consists of one active session and a handful of fields, which the hooks above can hold without any shared store. Components that need the same state receive it from a common ancestor. The project would revisit that choice only if state had to be shared across distant parts of the tree. The stylesheet is a single file, and no CSS framework is used.

Accessibility is considered in the alert design. Each banner has the `alert` role, and it conveys the level by an icon and its wording as well as by colour (Section 3.4).
