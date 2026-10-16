"""FastAPI application entrypoint (Phase 5 Steps 2-8, plus Phase 6
Step 1's CORS wiring).

Registers everything currently implemented: the ML inference router
(Section 26: ``POST /ml/predict``, ``GET /ml/models``), the dataset-info
router (``GET /datasets``), the health-check router (``GET /health``),
the scenario router (``GET /scenarios``, ``GET /scenarios/{id}``), the
simulation-session router (``POST /simulation/start``,
``POST /simulation/{id}/stop``, ``WS /simulation/{id}/stream``), the
session-metrics router (``GET /metrics/{session_id}``), and the
``InferenceRequestError`` -> HTTP 422 mapping Step 1's contract
defines. The ``lifespan`` hook below validates the scenario registry
once at startup (Section 12: "a malformed scenario fails fast and
visibly") -- it deliberately does NOT touch the ML inference service;
the model stays lazily loaded on first request exactly as Step 1
established, so ``GET /health`` continues to report
``model_service_loaded=False`` until an ``/ml/*``/``/datasets`` route
is actually hit, regardless of scenario validation.

Phase 6 Step 1 adds ``CORSMiddleware``, restricted to
``backend.app.core.settings.get_settings().cors_origins`` (Section 38:
"CORS restricted to the known frontend origin") -- the only change
this step makes here. It does not affect ``WS
/simulation/{id}/stream``: Starlette's ``CORSMiddleware`` governs HTTP
request/response headers only, and browsers do not apply the
fetch/XHR CORS model to the WebSocket handshake -- restricting that
handshake's origin is a distinct, unimplemented concern, not something
this middleware could do even if asked. Frontend, auth, database,
deployment, monitoring, and later Phase 6 steps remain unimplemented.

Core Phase 1 adds the patient/procedure/vessel/monitoring-session
routers (``backend.app.api.{patients,procedures,vessels,monitoring}``,
docs/STENTGUARD_ARCHITECTURE_DRAFT.md Section 43) and one line in
``lifespan`` that opens/schema-inits the local SQLite connection
(``backend.app.core.db``) -- every MVP route/behavior above is
otherwise unchanged. No auth, no real patient data, no clinical
decision support: these routers manage synthetic research/demo
records only (see ``backend.app.schemas.patient``'s own docstring).
"""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api.datasets import router as datasets_router
from backend.app.api.frontend import register_frontend
from backend.app.api.health import router as health_router
from backend.app.api.metrics import router as metrics_router
from backend.app.api.ml import router as ml_router
from backend.app.api.monitoring import router as monitoring_router
from backend.app.api.patients import router as patients_router
from backend.app.api.procedures import router as procedures_router
from backend.app.api.scenarios import router as scenarios_router
from backend.app.api.simulation import router as simulation_router
from backend.app.api.vessels import router as vessels_router
from backend.app.api.ward import router as ward_router
from backend.app.core.db import get_connection
from backend.app.core.settings import get_settings
from backend.app.schemas.inference import InferenceRequestError
from backend.app.services.inference import load_model_at_startup
from backend.app.services.scenario_registry import get_scenario_registry


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Section 12's own startup-validation requirement: load and
    validate every config/scenarios/*.yaml file once, here, so a
    malformed scenario fails the app's startup immediately and
    visibly, rather than surfacing lazily on some later request.
    Touches only the scenario registry -- never the ML inference
    service, never a dataset file.

    Core Phase 1 adds one line: opening/schema-initializing the local
    SQLite connection (``backend.app.core.db.get_connection``) so a
    filesystem/schema problem also fails fast and visibly at startup,
    matching the scenario registry's own convention -- never a dataset
    file, never the ML model.

    Also applies ``Settings.log_level`` to the root logger via
    ``logging.basicConfig`` -- exactly once, at startup, never
    re-applied mid-request."""
    logging.basicConfig(level=get_settings().log_level)
    get_scenario_registry()
    get_connection()
    # Load the frozen model now, so GET /health reports it loaded as soon as the
    # server answers. A failure is logged and reported by /health; the server still starts.
    load_model_at_startup()
    yield


app = FastAPI(
    title="StentGuard API",
    description=(
        "Non-clinical research prototype. ML predictions are a synthetic, "
        "physics-simulator-trained classification signal -- never a diagnosis. "
        "Confidence values are a model confidence signal, never a diagnostic "
        "probability (Section 6/21/44)."
    ),
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

app.include_router(ml_router)
app.include_router(datasets_router)
app.include_router(health_router)
app.include_router(scenarios_router)
app.include_router(simulation_router)
app.include_router(metrics_router)

# Core Phase 1: patient-centered monitoring foundation (docs/
# STENTGUARD_ARCHITECTURE_DRAFT.md Section 43). Purely additive --
# every route above is unchanged; none of these four share a path
# prefix with an existing MVP route.
app.include_router(patients_router)
app.include_router(procedures_router)
app.include_router(vessels_router)
app.include_router(monitoring_router)
app.include_router(ward_router)

# Single-origin deployment: serve the production frontend build at "/" and
# fall back to index.html for other non-API paths. Registered after every API
# router so the API routes are matched first (see backend/app/api/frontend.py).
register_frontend(app)


@app.exception_handler(InferenceRequestError)
async def handle_inference_request_error(request: Request, exc: InferenceRequestError) -> JSONResponse:
    """Maps Step 1's stable validation error codes to 422 Unprocessable
    Entity. Never leaks a stack trace, filesystem path, or internal
    exception detail -- `exc.code`/`str(exc)` are both already
    user-safe, human-authored messages (see
    backend/app/schemas/inference.py's InferenceRequestError)."""
    return JSONResponse(
        status_code=422,
        content={"error": {"code": exc.code, "message": str(exc)}},
    )
