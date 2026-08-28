"""Request/response models for the backend API.

ML inference's request/response contract (Section 26: `POST
/ml/predict`) is implemented in `inference.py` (Phase 5 Step 1:
framework-agnostic validation dataclasses, still the sole source of
truth for feature validation; Phase 5 Step 2 added the
`fastapi`/`pydantic`-based `MLPredictResponse` in `backend/app/api/ml.py`
once those dependencies were installed). Model-information response
models (Section 26: `GET /ml/models`) are implemented in `model.py`
(Phase 5 Step 3). Dataset-information response models (Section 26:
`GET /datasets`) are implemented in `dataset.py` (Phase 5 Step 4).
Health-check response models (Section 26: `GET /health`) are
implemented in `health.py` (Phase 5 Step 5). Scenario configuration
models (Section 12/26: `GET /scenarios`, `GET /scenarios/{id}`) are
implemented in `scenario.py` (Phase 5 Step 6A). Simulation-session
request/response models (Section 26: `POST /simulation/start`,
`POST /simulation/{id}/stop`) plus the WebSocket stream/control
message schemas (`WS /simulation/{id}/stream` -- Phase 5 Step 7) are
implemented in `simulation.py` (Phase 5 Step 6B-7). Session-metrics
response models (Section 26: `GET /metrics/{session_id}`) are
implemented in `metrics.py` (Phase 5 Step 8) -- the final planned
Phase 5 schema module.
"""
