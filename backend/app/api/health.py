"""Health-check router (Phase 5 Step 5; Section 26: ``GET /health``
"Liveness/readiness").

Contains no model, dataset, or persistence logic of its own --
``model_service_loaded`` is read via
``backend.app.services.inference.is_inference_service_loaded``, a
pure peek at the same process-wide singleton
``POST /ml/predict``/``GET /ml/models``/``GET /datasets`` already use
(Step 1). This endpoint never calls ``get_inference_service()`` itself
-- doing so would force a model load merely from a health check, which
a liveness/readiness probe must never do.
"""
from __future__ import annotations

from fastapi import APIRouter

from backend.app.schemas.health import HealthResponse
from backend.app.services.inference import is_inference_service_loaded, model_startup_error

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Liveness/readiness check",
    description=(
        "Liveness: a 200 response means the backend process is up and can "
        "handle HTTP requests. Readiness: `model_service_loaded` reports "
        "whether the frozen Phase 4 model is loaded. The model is loaded at startup; "
        "if that load failed, `model_error` gives the reason. This endpoint never itself loads, trains, refits, "
        "evaluates, or otherwise touches the model, any dataset, or any "
        "artifact on disk -- it only reads an already-computed in-memory flag."
    ),
)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        model_service_loaded=is_inference_service_loaded(),
        model_error=model_startup_error(),
    )
