# Chapter 3 — System Requirements

This chapter states the hardware and software on which the system was developed and measured (Sections 3.1 and 3.2), the functions it provides (Section 3.3), and the non-functional properties it was required to have, together with how each is enforced or measured (Section 3.4).

## 3.1 Hardware requirements

### 3.1.1 Development machine

The system was developed, tested and measured on a single laptop with no dedicated GPU. Its specification, read from the operating system, was a 12th-generation Intel Core i5-1235U processor (10 cores, 12 threads), 7.7 GB of memory as reported by the operating system, and Microsoft Windows 11 Home Single Language, build 10.0.26200 (Appendix D). No component of the system requires a GPU; this was a design constraint from the start (Section 1.3).

### 3.1.2 Measured load

The computational load of the system was measured on that machine on 2026-10-13, using a measurement script that is kept with the report (Appendix D). Two runs of the streaming measurement were made on the same day, and both are reported, because the start-up time differed by a factor of about 2.4 between them.

- One call of the simulator, which computes a complete 10-second trajectory, took between 1.4 and 2.1 ms, the mean of each of six batches of 300 calls.
- Starting monitoring of Patient E, which includes the patient's run, the healthy-reference run and the 152-step progression plan, took 0.128 s in the first run and 0.309 s in the second. Building the progression plan alone took between 0.27 and 0.33 s over six repeated builds.
- While one session streamed for about 30 s, the backend delivered 743 frames in the first run (24.7 frames per second against a target of 25 Hz) and 747 frames in the second (24.8 frames per second). CPU time while streaming was 3.3 s in the first run, about 11 % of one core, and 7.2 s in the second, about 24 % of one core.
- The backend process reached a peak working set of 248 MB and 247 MB in the two runs. The measurement included the in-process test client, which accounts for part of that figure.

### 3.1.3 Minimum requirement (estimate)

The following minimum is an **estimate** derived from the measured load above and the measured disk footprint (Appendix D). It was not tested on a machine of this specification:

- a 64-bit dual-core processor;
- 4 GB of memory, allowing for the backend's measured peak of about 250 MB, the frontend development server and a web browser;
- 1 GB of free disk space: the Python environment (478 MB), the frontend's installed packages (94 MB) and the working tree with its dataset and model (34 MB) together measured about 606 MB;
- no GPU.

## 3.2 Software requirements

Table 3.1 lists the software the system depends on. The minimum versions are those declared in the Python project file and the frontend package manifest. The versions used are those pinned in the Python lock file and those installed for the frontend test run of 2026-10-13 (Appendix D). The backend uses FastAPI [19] and the frontend React [20]; the classifier and its evaluation use scikit-learn [17].

*Table 3.1 Software stack and versions.*

| Component | Role | Required | Used |
|---|---|---|---|
| Python | Backend, simulator, dataset and ML pipeline | ≥ 3.11 | 3.11.9 |
| FastAPI | REST and WebSocket API | ≥ 0.110 | 0.141.1 |
| Uvicorn (standard) | ASGI server | ≥ 0.27 | 0.52.4 |
| Pydantic / pydantic-settings | Request and response schemas; settings | ≥ 2.6 / ≥ 2.2 | 2.13.5 / 2.15.0 |
| scikit-learn | Classifiers, metrics, calibration | ≥ 1.4 | 1.9.1 |
| NumPy | Dependency of scikit-learn; version recorded in the model manifest | ≥ 1.26 | 2.4.6 |
| pyarrow | Parquet files for the dataset | ≥ 15.0 | 25.0.1 |
| joblib | Model serialisation | ≥ 1.3 | 1.6.0 |
| PyYAML | Preset scenario files | ≥ 6.0 | 6.0.3 |
| SQLite (Python `sqlite3`) | Patient records and monitoring history | standard library | standard library |
| pytest, pytest-asyncio, httpx, hypothesis | Backend tests | ≥ 8.0, ≥ 0.23, ≥ 0.27, ≥ 6.98 | 9.1.1, 1.4.0, 0.28.1, 6.168.0 |
| Node.js / npm | Frontend build and tests | 24.11.1 / 11.6.2 (the versions on which the frontend tests passed) | 24.11.1 / 11.6.2 |
| React, React DOM | User interface | ^18.3.1 | 18.3.1 |
| TypeScript | Typed frontend code | ^5.5.3 | 5.9.3 |
| Vite | Development server and build | ^5.4.0 | 5.4.21 |
| Vitest, Testing Library, jsdom | Frontend tests | ^2.1.8, ^16.0.1, ^25.0.1 | 2.1.9, 16.3.2, 25.0.1 |
| Web browser | Runs the dashboard; must support WebSocket and Canvas 2D | — | Google Chrome |

The frontend deliberately uses no charting library, no state-management library and no CSS framework: charts are drawn as inline SVG, the vessel is drawn with the Canvas 2D API, and state is held in React hooks (Section 4.6). The database is accessed through the standard library without an object-relational mapper (Section 4.4).

## 3.3 Functional requirements

Table 3.2 lists the functions the system provides, each mapped to the route or component that implements it. All routes are registered in the application entry point; there are 39 in total, of which 37 are HTTP operations and two are WebSocket endpoints (Section 4.5).

*Table 3.2 Functional requirements traced to routes and components.*

| ID | Requirement | Route(s) | Component(s) |
|---|---|---|---|
| FR1 | List patients with vessel, lesion, stent, narrowing after the stent and starting status | `GET /monitoring/patient-overview` | PatientList |
| FR2 | Record a synthetic patient, procedure, vessel, lesion and stent, including an optional simulated progression. Creation is through the API and the seed script; the interface has no creation form | `POST /patients`, `POST /procedures`, `POST /vessels`, `POST /vessels/{id}/lesions`, `POST /vessels/{id}/stents` | Demo-patient seeding script (Appendix D); no UI component |
| FR3 | Start and stop monitoring of a patient's vessel | `POST /monitoring/sessions`, `POST /monitoring/sessions/{id}/start`, `POST /monitoring/sessions/{id}/stop` | SimulationPanel, useSimulation |
| FR4 | Stream the simulated vessel continuously beside a simulated healthy reference, with pause, resume and stop | `WS /simulation/{session_id}/stream` | useSimulationStream, VesselCanvas, MetricsPanel |
| FR5 | Compare patient and reference at every frame and show a three-level status, a trend and the progression state | (`comparison` block of each stream frame) | ComparisonPanel, StatusOverview (header status) |
| FR6 | Classify the flow state of each new signal window with the trained model | (`ml_prediction` of each stream frame); `POST /ml/predict` | MLPredictionPanel |
| FR7 | Alert the user when the status changes, and record status changes, trend warnings and alarm changes as events | `GET /monitoring/sessions/{id}/events` | AlertBanner, useSessionTrace |
| FR8 | Keep and return the monitoring history | `GET /monitoring/sessions/{id}/measurements`, `…/measurements/recent`, `…/predictions`, `…/events` | EventTimeline; measurements and predictions through typed client wrappers |
| FR9 | Report session metrics for the patient and the reference | `GET /metrics/{session_id}` | MetricsPanel |
| FR10 | List the preset scenarios and report the served model and its dataset | `GET /scenarios`, `GET /scenarios/{id}`, `GET /ml/models`, `GET /datasets`, `GET /health` | StatusOverview |
| FR11 | Seed the seven synthetic demonstration patients (A to G), without duplicates on a re-run | — | Demo-patient seeding script (Appendix D) |
| FR12 | Monitor every patient with a deployed stent at once: start and stop the ward, and show one tile per patient with its status, narrowing, ratio, classifier class and a sparkline | `POST /ward/start`, `POST /ward/stop`, `GET /ward/status`, `GET /ward/snapshot`, `WS /ward/stream` | WardView, WardTile |
| FR13 | Raise, escalate, clear and record a warning or critical alarm for each change of a patient's status; raise alarms at ward start for patients already outside the healthy range | (alarm fields of the ward summary); events `ward_alarm_raised` and `ward_alarm_cleared` | AlarmEngine (backend), AlarmBar, alarmRules |
| FR14 | Acknowledge an alarm, which stops its sound but keeps it on screen while its condition lasts, and record the acknowledgement | `POST /ward/alarms/{alarm_id}/acknowledge`; event `ward_alarm_acknowledged` | WardView, WardTile |
| FR15 | Silence all alarm sound for two minutes, with a visible countdown, and let the user enable alarm sound and desktop notifications | (no route; the silence is a browser setting) | WardView, alarmSound |

## 3.4 Non-functional requirements

Table 3.3 lists the non-functional requirements and states, for each, how it is enforced in the code or how it was measured.

*Table 3.3 Non-functional requirements and how each is enforced or measured.*

| ID | Requirement | How it is enforced or measured |
|---|---|---|
| NFR1 | Non-clinical framing everywhere | One `NON_CLINICAL_DISCLAIMER` constant attached to every prediction-carrying response; an always-rendered disclaimer banner in the interface (Appendix D). |
| NFR2 | Real-time pacing | Frames are emitted at 25 Hz, 1:1 with simulated time (`BACKEND_EMIT_HZ = 25.0`; Section 5.5). Measured: 24.7 and 24.8 frames/s (Section 3.1.2). |
| NFR3 | Continuous operation with no time limit, and no session left running without a viewer | Whole cardiac cycles are repeated after the first pass; a disconnect stops the session (Section 5.5). |
| NFR4 | Smooth progression | Each step changes narrowing by at most 1 percentage point (`MAX_STEP_PP`; Section 5.6) and switches at the flow minimum of a beat. The largest jump at a switch is about 15 % of the largest jump inside a beat, checked by a test (Section 5.6). |
| NFR5 | Stable trend label | Hysteresis: the trend leaves "stable" above 0.001 per s and returns below 0.0005 per s (Section 5.6); a test checks that an oscillating rate changes the label at most once. |
| NFR6 | Reproducibility | Seeded sampling and deterministic splits; committed experiment records with artifact hashes; identical metrics under Python 3.11.9 and 3.12.3 (Section 5.2; Section 5.3; Appendix D). |
| NFR7 | No leakage of the label into the features | Ground-truth columns are kept as metadata only, and a validation check raises an error if one reaches the feature matrix; splits are by case (Section 5.2). |
| NFR8 | Accessible alerts | Banners use `role="alert"` and convey the level by icon, wording and border pattern as well as colour (Section 4.6). |
| NFR9 | Bounded resource use | Measurements are written at most once per simulated second (`MEASUREMENT_RECORD_INTERVAL_S = 1.0`) and predictions only on change; the whole-session trace in the browser is bounded at 400 points (Section 4.4; Section 4.6). Measured backend peak: about 250 MB (Section 3.1.2). |
| NFR10 | Testability | 1,738 backend, simulation and ML tests and 466 frontend tests, all passing on the final run, with a clean type check (Table 7.1). |
| NFR11 | Accessibility: WCAG AA contrast and labels in both themes; every control keyboard operable; the blood-flow animation replaced by static chevrons when the operating system asks for reduced motion | Automated axe scans of every captured screen, with no serious or critical violation (Section 7.3); keyboard stepping on the chart tooltips (Section 4.6); the reduced-motion branch of the vessel canvas (Section 5.7) |
| NFR12 | Alarm behaviour is the same for every patient and every run: the rules are fixed and stated (Section 5.8) and the backend alone decides when an alarm is raised | Rules written in the header of the alarm engine and checked by the ward tests (Section 7.4) |
| NFR13 | Bounded ward load: one shared scoring call per tick for all ward patients, and a measured CPU and prediction-gap figure for seven patients | Measured over 120 s before and after batching (Section 8.4) |
