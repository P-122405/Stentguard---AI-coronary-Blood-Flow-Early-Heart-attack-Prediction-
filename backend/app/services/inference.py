"""ML inference service (Phase 5 Step 1).

Section 25's own boundary: "``services/`` -- thin glue to the
simulation and ML packages, imported as libraries -- never
reimplemented in the backend". This module contains no model
construction, training, evaluation, or dataset-loading code -- Section
20/21's training pipeline (``ml.stentguard_ml.training``/
``model_selection``/``evaluation``) is a completely separate concern
this module never touches or imports.

The frozen production model is loaded via
``ml.stentguard_ml.persistence.load_model`` -- never ``joblib.load``
directly, and never a ``train_*``/``select_best_candidate`` function --
so model-loading/validation logic is never duplicated between this
service and Step 7's own persistence module.

Request flow (the only path this module implements):

    request -> [schemas/inference.py: validate + canonical order]
            -> InferenceRequest
            -> InferenceService.predict()
            -> [this module: .predict_proba() on the already-fitted model]
            -> InferenceResponse

No training or evaluation step belongs anywhere in that path --
``InferenceService`` never calls ``.fit()``, never accesses a
train/val/test split, and never imports the dataset loader.
"""
from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from sklearn.ensemble import RandomForestClassifier

from backend.app.schemas.inference import (
    CANONICAL_CLASS_LABELS,
    InferenceRequest,
    InferenceResponse,
)
from ml.stentguard_ml.persistence import DEFAULT_MODEL_VERSION, ModelManifest, load_model

logger = logging.getLogger(__name__)
_REPO_ROOT = Path(__file__).resolve().parents[3]

# The canonical production dataset version this service's model was
# trained against (Phase 4 Step 5/7's own frozen result -- see
# models/random_forest_v1/manifest.json's dataset_provenance). Passed
# to persistence.load_model's own expected_dataset_version check
# (reused, not reimplemented) so this service refuses to silently
# start serving a model trained against a different dataset.
PRODUCTION_DATASET_VERSION = "0.1.0"


@dataclass(frozen=True)
class InferenceService:
    """Wraps one already-loaded, already-fitted Random Forest + its
    manifest. Never calls ``.fit()`` -- ``predict()`` only ever calls
    ``.predict_proba()`` on the wrapped estimator."""

    model: RandomForestClassifier
    manifest: ModelManifest

    @property
    def model_version(self) -> str:
        return self.manifest.model_version

    def predict(self, request: InferenceRequest) -> InferenceResponse:
        """Score one already-validated ``InferenceRequest``. Read-only:
        never refits, never mutates ``self.model``, never accesses a
        dataset split."""
        row = request.as_ordered_row()
        return self._response_for(self.model.predict_proba(row)[0])

    def predict_many(self, requests: Sequence[InferenceRequest]) -> list[InferenceResponse]:
        """Score several already-validated requests in ONE ``predict_proba``
        call. Each result is the one ``predict`` returns for that request:
        a forest scores every row independently, so batching changes the
        cost of the call, never its values. Returns one response per
        request, in order."""
        if not requests:
            return []
        rows = [row for request in requests for row in request.as_ordered_row()]
        return [self._response_for(probabilities) for probabilities in self.model.predict_proba(rows)]

    def _response_for(self, probabilities) -> InferenceResponse:
        class_index = int(probabilities.argmax())
        predicted_class = str(self.model.classes_[class_index])
        confidence = float(probabilities[class_index])

        if predicted_class not in CANONICAL_CLASS_LABELS:
            raise ValueError(
                "loaded model produced a class label outside the canonical "
                f"severity classes {CANONICAL_CLASS_LABELS}: {predicted_class!r}"
            )

        return InferenceResponse(
            flow_state=predicted_class,
            confidence=confidence,
            model_version=self.model_version,
        )


def load_inference_service(
    model_version: str = DEFAULT_MODEL_VERSION,
    *,
    expected_dataset_version: str | None = PRODUCTION_DATASET_VERSION,
) -> InferenceService:
    """Load the persisted production model + manifest via
    ``ml.stentguard_ml.persistence.load_model`` (never ``joblib.load``,
    never a training function) and wrap it in an ``InferenceService``.

    Always loaded fresh -- no caching here; see ``get_inference_service``
    for the process-wide singleton a future FastAPI dependency would
    use instead of reloading the artifact on every request.
    """
    model, manifest = load_model(model_version, expected_dataset_version=expected_dataset_version)
    return InferenceService(model=model, manifest=manifest)


_service_singleton: InferenceService | None = None


def get_inference_service() -> InferenceService:
    """Process-wide singleton: loads the production model once and
    reuses it thereafter -- the "load once, reuse via dependency
    injection" pattern Section 25's ``services/`` layer calls for. A
    future FastAPI route wires this in as
    ``Depends(get_inference_service)``; this function has no FastAPI
    dependency itself, so it can be exercised directly in tests
    without fastapi/uvicorn installed.
    """
    global _service_singleton
    if _service_singleton is None:
        _service_singleton = load_inference_service()
    return _service_singleton


def reset_inference_service_cache() -> None:
    """Test-only hook to clear the process-wide singleton between
    tests. Never called from production code."""
    global _service_singleton
    _service_singleton = None


def is_inference_service_loaded() -> bool:
    """Whether the process-wide singleton has already been populated
    (e.g. by a prior ``/ml/predict``/``/ml/models``/``/datasets``
    request) -- a pure, read-only peek at ``_service_singleton`` that
    never itself triggers a load (Phase 5 Step 5's ``GET /health``
    readiness signal relies on exactly this: a liveness/readiness
    probe must never have the side effect of loading a model)."""
    return _service_singleton is not None


_startup_error: str | None = None


def load_model_at_startup() -> str | None:
    """Load the production model once, when the server starts. Returns
    None on success. On failure it logs the error and returns a short
    description (the exception type and its message, with the repository
    path removed), so the server still starts and ``GET /health`` can say
    why the model is not available. Never raises."""
    global _startup_error
    try:
        get_inference_service()
    except Exception as exc:  # the server must start even if the artifact is missing or broken
        message = str(exc).replace(str(_REPO_ROOT), "<repo>")
        _startup_error = f"{type(exc).__name__}: {message}"
        logger.error("the model did not load at startup: %s", _startup_error)
    else:
        _startup_error = None
    return _startup_error


def model_startup_error() -> str | None:
    """The startup load error, or None when the model is loaded (or no load has failed)."""
    return None if is_inference_service_loaded() else _startup_error
