"""Glue services connecting the backend to the simulation and ML
packages (Section 25).

ML inference is implemented in `inference.py` (Phase 5 Step 1): loads
the frozen Phase 4 Random Forest via
`ml.stentguard_ml.persistence.load_model` and serves predictions
against already-validated requests -- no model construction, training,
or dataset access happens here. `inference.py` also exposes
`is_inference_service_loaded()` (Phase 5 Step 5): a pure, read-only
peek at the singleton's loaded state for `GET /health`'s readiness
signal -- never triggers a load itself. Dataset-information reporting
is implemented in `dataset_info.py` (Phase 5 Step 4): reads the
already-persisted Phase 3 dataset-generation experiment record for
whichever dataset the served model was trained against -- no dataset
file access, no recomputation. Scenario-registry loading (Section 12)
is implemented in `scenario_registry.py` (Phase 5 Step 6A): loads and
validates `config/scenarios/*.yaml` through the Pydantic schema at
application startup -- never executes a simulation, never writes to a
scenario file. Simulation-session lifecycle (session start/stop) is
implemented in `simulation_session.py` (Phase 5 Step 6B): runs the
real Phase 2 simulator (`simulation.stentguard_sim.scenarios.presets
.simulate`/`simulate_after_stent`) synchronously via an in-memory
session store -- no new physics logic, no persistence beyond process
memory (Section 29 scopes session history to Core/SQLite, not MVP).
WebSocket streaming of a session's cached trajectory (Section 24) is
implemented in `simulation_stream.py` (Phase 5 Step 7): paces the
already-computed trajectory out over wall-clock time, folding in a
periodic `ml_prediction` via Phase 3's own
`datasets.stentguard_datasets.features.extract_features_from_result`
and Step 1's `inference.get_inference_service` -- no new physics,
windowing, or ML logic; no second model-loading/cache mechanism.
Session metrics (`GET /metrics/{session_id}`, Phase 5 Step 8 -- the
final planned Phase 5 endpoint) has no service module of its own: it
is a pure, read-only transform (`backend.app.schemas.metrics
.SessionMetrics.from_result`) over `simulation_session.py`'s own
already-cached trajectory, reusing the same `SimulationSessionStore`
-- no second session store.
"""
