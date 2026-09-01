"""ML inference router (Phase 5 Steps 2-3; Section 26: ``POST /ml/predict``
"Run inference against a feature window" and ``GET /ml/models`` "List
available model versions + evaluation summaries").

Wires the already-implemented Step 1 contract/service
(``backend.app.schemas.inference``, ``backend.app.services.inference``)
into a FastAPI route. This module contains no model logic, no request
validation logic, and no model-loading logic of its own -- everything
below is orchestration over Step 1's existing functions.

Design note -- why the request body is a raw ``dict``, not a typed
pydantic model: pydantic v2's default (lax) ``float`` field silently
*accepts and coerces* ``True``/``False`` to ``1.0``/``0.0`` and numeric
strings like ``"72.5"`` to ``72.5`` (verified empirically against the
installed pydantic version before choosing this design, not assumed).
Declaring the 17 features as typed pydantic ``float`` fields would
therefore let bool/string values silently pass through as valid
numbers *before* Step 1's ``validate_inference_request`` ever saw the
original value -- directly defeating its explicit
"reject bool"/"reject non-numeric string" contract. The request
parameter is instead ``dict[str, Any]``: FastAPI/Starlette still
reject a non-JSON body or a non-object top-level JSON value with 422
on their own (no extra code needed here), while every leaf value keeps
its exact original JSON-decoded Python type (bool stays ``bool``, a
string stays ``str``, ``null`` stays ``None``) all the way into
``validate_inference_request`` -- the sole source of truth for feature
validation, never re-implemented here. A documentation-only OpenAPI
schema (derived from ``MODEL_FEATURE_COLUMNS``, never hand-duplicated)
is attached via ``openapi_extra`` so ``GET /openapi.json`` still shows
the real 17-field shape, without pydantic performing any validation of
its own on the live request.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from backend.app.schemas.inference import (
    MODEL_FEATURE_COLUMNS,
    NON_CLINICAL_DISCLAIMER,
    validate_inference_request,
)
from backend.app.schemas.model import ModelInfo, ModelsResponse
from backend.app.services.inference import InferenceService, get_inference_service

router = APIRouter(prefix="/ml", tags=["ml"])

# Documentation-only request schema for GET /openapi.json -- generated
# from the canonical MODEL_FEATURE_COLUMNS, never hand-duplicated.
# Attached via openapi_extra below; the route's actual parameter type
# (dict[str, Any]) is what governs real request handling, per the
# module docstring's design note.
_ML_PREDICT_REQUEST_SCHEMA: dict[str, Any] = {
    "type": "object",
    "title": "MLPredictRequest",
    "description": (
        "Exactly the 17 approved model feature values "
        "(ml.stentguard_ml.features.loader.MODEL_FEATURE_COLUMNS), keyed by "
        "canonical feature name. No other keys are accepted -- leakage and "
        "bookkeeping columns are explicitly rejected."
    ),
    "properties": {name: {"type": "number"} for name in MODEL_FEATURE_COLUMNS},
    "required": list(MODEL_FEATURE_COLUMNS),
    "additionalProperties": False,
}


class MLPredictResponse(BaseModel):
    """Section 24's own ``ml_prediction`` payload shape --
    ``{"flow_state": "moderate", "confidence": 0.82}`` -- plus
    ``model_version`` for provenance."""

    flow_state: str = Field(
        ...,
        description="Predicted flow-state / severity class: healthy, mild, moderate, or severe.",
        examples=["moderate"],
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description=(
            "The frozen model's own predict_proba value for the predicted class. "
            "This is a MODEL CONFIDENCE signal only -- it is never a diagnostic "
            "probability, a claim of medical certainty, or a medical diagnosis "
            "(Section 21/44)."
        ),
        examples=[0.82],
    )
    model_version: str = Field(
        ...,
        description="The persisted model version that produced this prediction.",
        examples=["random_forest_v1"],
    )
    disclaimer: str = Field(
        default=NON_CLINICAL_DISCLAIMER,
        description=(
            "Structural non-clinical disclaimer (Section 6/38), identical to the "
            "one carried by the WebSocket stream's own `ml_prediction.disclaimer` "
            "field -- both import the same "
            "`backend.app.schemas.inference.NON_CLINICAL_DISCLAIMER` constant, so "
            "the two surfaces cannot independently drift."
        ),
        examples=[NON_CLINICAL_DISCLAIMER],
    )


class MLPredictErrorDetail(BaseModel):
    code: str = Field(..., description="Stable, machine-readable validation failure reason.")
    message: str = Field(..., description="Human-readable explanation.")


class MLPredictErrorResponse(BaseModel):
    error: MLPredictErrorDetail


@router.post(
    "/predict",
    response_model=MLPredictResponse,
    summary="Run inference against one feature window",
    description=(
        "Runs the frozen Phase 4 Random Forest (models/random_forest_v1/) against "
        "one already-windowed feature vector and returns the predicted "
        "flow-state/severity class plus a model confidence score. `confidence` is "
        "the model's own predict_proba value -- never a diagnostic probability, "
        "medical certainty claim, or diagnosis (Section 21/44). No training, "
        "refitting, model selection, calibration, or dataset access happens on "
        "this path."
    ),
    responses={
        422: {
            "model": MLPredictErrorResponse,
            "description": (
                "The request body is missing a required feature, includes an "
                "unknown/leakage/bookkeeping feature, or a feature value is "
                "non-numeric, NaN, or infinite."
            ),
        },
    },
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": _ML_PREDICT_REQUEST_SCHEMA}},
        }
    },
)
def predict(
    payload: dict[str, Any],
    service: InferenceService = Depends(get_inference_service),
) -> MLPredictResponse:
    """Validate `payload` (Step 1's own contract), score it against the
    already-loaded singleton `service` (Step 1's own service -- loaded
    once at first request, reused thereafter; never reloaded here),
    and return the response. Raises `InferenceRequestError` on an
    invalid payload -- mapped to HTTP 422 by the handler registered in
    `backend/app/main.py`, never caught or reinterpreted here.
    """
    request = validate_inference_request(payload)
    result = service.predict(request)
    return MLPredictResponse(
        flow_state=result.flow_state,
        confidence=result.confidence,
        model_version=result.model_version,
    )


@router.get(
    "/models",
    response_model=ModelsResponse,
    summary="List available model versions",
    description=(
        "Informational only: describes the model(s) currently served by this "
        "backend (model version, type, dataset version, canonical class labels, "
        "feature schema, hyperparameters, and the already-computed Step 5 "
        "test-split evaluation summary). Never trains, refits, selects, "
        "evaluates, calibrates, or touches a dataset split -- it only reads the "
        "already-persisted manifest of the same model already loaded by "
        "POST /ml/predict's own singleton service."
    ),
)
def list_models(service: InferenceService = Depends(get_inference_service)) -> ModelsResponse:
    """Reuses the exact same process-wide `InferenceService` singleton
    `POST /ml/predict` uses (`Depends(get_inference_service)` -- no
    second model load, no second cache) and reports its already-loaded
    manifest. Read-only: never calls `.fit()`, never accesses a
    dataset split, never re-selects or re-evaluates anything.
    """
    return ModelsResponse(models=[ModelInfo.from_manifest(service.manifest)])
