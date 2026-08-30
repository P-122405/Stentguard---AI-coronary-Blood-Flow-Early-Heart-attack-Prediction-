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
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.app.api.datasets import router as datasets_router
from backend.app.api.health import router as health_router
from backend.app.api.metrics import router as metrics_router
from backend.app.api.ml import router as ml_router
from backend.app.api.scenarios import router as scenarios_router
from backend.app.api.simulation import router as simulation_router
from backend.app.core.settings import get_settings
from backend.app.schemas.inference import InferenceRequestError
from backend.app.services.scenario_registry import get_scenario_registry


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Section 12's own startup-validation requirement: load and
    validate every config/scenarios/*.yaml file once, here, so a
    malformed scenario fails the app's startup immediately and
    visibly, rather than surfacing lazily on some later request.
    Touches only the scenario registry -- never the ML inference
    service, never a dataset file."""
    get_scenario_registry()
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
