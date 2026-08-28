"""REST + WebSocket routers: /health, /scenarios, /simulation, /metrics,
/ml, /datasets (Section 26). All six are now implemented -- this
completes the planned Phase 5 endpoint set.

`/ml` -- `POST /ml/predict` (Phase 5 Step 2) and `GET /ml/models`
(Phase 5 Step 3) -- is implemented in `ml.py`. `/datasets` (Phase 5
Step 4) is implemented in `datasets.py`. `/health` (Phase 5 Step 5) is
implemented in `health.py`. `/scenarios` (`GET /scenarios`,
`GET /scenarios/{id}` -- Phase 5 Step 6A) is implemented in
`scenarios.py`. `/simulation` (`POST /simulation/start`,
`POST /simulation/{id}/stop` -- Phase 5 Step 6B; `WS
/simulation/{id}/stream` -- Phase 5 Step 7) is implemented in
`simulation.py`. `/metrics` (`GET /metrics/{session_id}` -- Phase 5
Step 8) is implemented in `metrics.py`.
"""
