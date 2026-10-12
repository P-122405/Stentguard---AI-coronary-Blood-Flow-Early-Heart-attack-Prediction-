# Chapter 3 — System Requirements

This chapter states the hardware and software on which the system was developed and measured (Sections 3.1 and 3.2), the functions it provides (Section 3.3), and the non-functional properties it was required to have, together with how each is enforced or measured (Section 3.4).

## 3.1 Hardware requirements

### 3.1.1 Development machine

The system was developed, tested and measured on a single laptop with no dedicated GPU. Its specification, read from the operating system, was a 12th-generation Intel Core i5-1235U processor (10 cores, 12 threads), 7.7 GB of memory as reported by the operating system, and Microsoft Windows 11 Home Single Language, build 10.0.26200 (`docs/report/measurements/load_2026-10-13.md`). No component of the system requires a GPU; this was a design constraint from the start (`docs/STENTGUARD_ARCHITECTURE_DRAFT.md` §4).

### 3.1.2 Measured load

The computational load of the system was measured on that machine (`docs/report/measurements/load_2026-10-13.md`, using `docs/report/measurements/measure_load.py`):

- One call of the simulator, which computes a complete 10-second trajectory, takes about 2 ms (`PROJECT_CONTEXT.md` §4).
- Starting monitoring of Patient E took 0.128 s, including the patient's run, the healthy-reference run and the 152-step progression plan. Building the plan alone was measured separately at about 0.15 s (`docs/api.md`, "Simulated progression"); the two figures come from different runs, and together they show that the start time is dominated by the plan.
- While one session streamed for 30 s, the backend delivered 743 frames, or 24.7 frames per second against a target of 25 Hz, and used 3.3 s of CPU time, about 11 % of one core.
- The backend process reached a peak working set of 248 MB, including the in-process test client used for the measurement.

### 3.1.3 Minimum requirement (estimate)

The following minimum is an **estimate** derived from the measured load above and the measured disk footprint (`docs/report/measurements/load_2026-10-13.md`); it was not tested on a machine of this specification:

- a 64-bit dual-core processor;
- 4 GB of memory, allowing for the backend's measured peak of 248 MB, the frontend development server and a web browser;
- 1 GB of free disk space: the Python environment (478 MB), the frontend's installed packages (94 MB) and the working tree with its dataset and model (34 MB) together measured about 606 MB;
- no GPU.

## 3.2 Software requirements

Table 3.1 lists the software the system depends on. The minimum versions are those declared in `pyproject.toml` and `frontend/package.json`; the versions used are those pinned in `requirements-lock.txt` for Python and those installed for the frontend test runs of 2026-10-13. The backend uses FastAPI [19] and the frontend React [20]; the classifier and its evaluation use scikit-learn [17].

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
| Node.js / npm | Frontend build and tests | 24.18.0 / 11.16.0 (`README.md`) | 24.11.1 / 11.6.2 |
| React, React DOM | User interface | ^18.3.1 | ^18.3.1 |
| TypeScript | Typed frontend code | ^5.5.3 | ^5.5.3 |
| Vite | Development server and build | ^5.4.0 | ^5.4.0 |
| Vitest, Testing Library, jsdom | Frontend tests | ^2.1.8, ^16.0.1, ^25.0.1 | ^2.1.8, ^16.0.1, ^25.0.1 |
| Web browser | Runs the dashboard; must support WebSocket and Canvas 2D | — | Google Chrome |

The frontend deliberately uses no charting library, no state-management library and no CSS framework: charts are drawn as inline SVG, the vessel is drawn with the Canvas 2D API, and state is held in React hooks (`PROJECT_CONTEXT.md` §2). The database is accessed through the standard library without an object-relational mapper (`PROJECT_CONTEXT.md` §6).

## 3.3 Functional requirements

Table 3.2 lists the functions the system provides, each mapped to the route or component that implements it. All routes are registered in `backend/app/main.py`; there are 33 in total (`PROJECT_CONTEXT.md` §5; `docs/api.md`).

*Table 3.2 Functional requirements traced to routes and components.*

| ID | Requirement | Route(s) | Component(s) |
|---|---|---|---|
| FR1 | List patients with vessel, lesion, stent, narrowing after the stent and starting status | `GET /monitoring/patient-overview` | `PatientList.tsx` |
| FR2 | Record a synthetic patient, procedure, vessel, lesion and stent, including an optional simulated progression | `POST /patients`, `POST /procedures`, `POST /vessels`, `POST /vessels/{id}/lesions`, `POST /vessels/{id}/stents` | `ClinicalContextPanel.tsx` |
| FR3 | Start and stop monitoring of a patient's vessel | `POST /monitoring/sessions`, `POST /monitoring/sessions/{id}/start`, `POST /monitoring/sessions/{id}/stop` | `SimulationPanel.tsx`, `useSimulation.ts` |
| FR4 | Stream the simulated vessel continuously beside a simulated healthy reference, with pause, resume and stop | `WS /simulation/{session_id}/stream` | `useSimulationStream.ts`, `VesselCanvas.tsx`, `MetricsPanel.tsx` |
| FR5 | Compare patient and reference at every frame and show a three-level status, a trend and the progression state | (`comparison` block of each stream frame) | `ComparisonPanel.tsx` |
| FR6 | Classify the flow state of each new signal window with the trained model | (`ml_prediction` of each stream frame); `POST /ml/predict` | `MLPredictionPanel.tsx` |
| FR7 | Alert the user when the status changes, and record status changes and trend warnings as events | `GET /monitoring/sessions/{id}/events` | `AlertBanner.tsx`, `useSessionTrace.ts` |
| FR8 | Keep and return the monitoring history | `GET /monitoring/sessions/{id}/measurements`, `…/measurements/recent`, `…/predictions`, `…/events` | Events shown in `core/EventTimeline.tsx`; measurements and predictions available through typed wrappers in `api/coreClient.ts` |
| FR9 | Report session metrics for the patient and the reference | `GET /metrics/{session_id}` | `MetricsPanel.tsx` |
| FR10 | List the preset scenarios and report the served model and its dataset | `GET /scenarios`, `GET /scenarios/{id}`, `GET /ml/models`, `GET /datasets`, `GET /health` | `StatusOverview.tsx` |
| FR11 | Seed the five synthetic demonstration patients, without duplicates on a re-run | — | `scripts/seed_demo_patients.py` |

## 3.4 Non-functional requirements

Table 3.3 lists the non-functional requirements and states, for each, how it is enforced in the code or how it was measured.

*Table 3.3 Non-functional requirements and how each is enforced or measured.*

| ID | Requirement | How it is enforced or measured |
|---|---|---|
| NFR1 | Non-clinical framing everywhere | One `NON_CLINICAL_DISCLAIMER` constant (`backend/app/schemas/inference.py`) attached to every prediction-carrying response; an always-rendered `DisclaimerBanner` in the interface (`PROJECT_CONTEXT.md` §10). |
| NFR2 | Real-time pacing | Frames are emitted at 25 Hz, 1:1 with simulated time (`BACKEND_EMIT_HZ = 25.0`, `simulation_stream.py`; `docs/simulation_methodology.md` §5). Measured: 24.7 frames/s (§3.1.2). |
| NFR3 | Continuous operation with no time limit, and no session left running without a viewer | Whole cardiac cycles are repeated after the first pass; a disconnect stops the session (`simulation_stream.py` module docstring; `docs/api.md`). |
| NFR4 | Smooth progression | Each step changes narrowing by at most 1 percentage point (`MAX_STEP_PP`, `progression.py`) and switches at the flow minimum of a beat; the largest jump at a switch is about 16 % of the largest jump inside a beat, checked by a test (`docs/demo_script.md`, Q15). |
| NFR5 | Stable trend label | Hysteresis: the trend leaves "stable" above 0.001 per s and returns below 0.0005 per s (`progression.py`); a test checks that an oscillating rate changes the label at most once. |
| NFR6 | Reproducibility | Seeded sampling and deterministic splits; committed experiment records with artifact hashes; identical metrics under Python 3.11.9 and 3.12.3 (`docs/dataset_methodology.md` §11; `docs/ml_methodology.md` §9). |
| NFR7 | No leakage of the label into the features | Ground-truth columns are kept as metadata only, and `check_leakage_columns` raises an error if one reaches the feature matrix; splits are by case (`docs/dataset_methodology.md` §8). |
| NFR8 | Accessible alerts | Banners use `role="alert"` and convey the level by icon, wording and border pattern as well as colour (`AlertBanner.tsx`). |
| NFR9 | Bounded resource use | Measurements are written at most once per simulated second (`MEASUREMENT_RECORD_INTERVAL_S = 1.0`) and predictions only on change; the whole-session trace in the browser is bounded at 400 points (`useSessionTrace.ts`). Measured backend peak: 248 MB (§3.1.2). |
| NFR10 | Testability | 1,694 backend, simulation and ML tests and 395 frontend tests, all passing on 2026-10-13, with a clean type check and production build (`README.md`, "Testing"). |
