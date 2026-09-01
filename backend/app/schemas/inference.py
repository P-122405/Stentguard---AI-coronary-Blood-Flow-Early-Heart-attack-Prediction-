"""Request/response contract for ML inference (Phase 5 Step 1;
`docs/STENTGUARD_ARCHITECTURE_DRAFT.md` Section 26: `POST /ml/predict`
"Run inference against a feature window"; Section 24's WebSocket
payload shows the exact response shape this contract follows:
``"ml_prediction": {"flow_state": "moderate", "confidence": 0.82}``).

Dependency note (see the Step 1 report): ``fastapi``/``pydantic`` are
declared in ``pyproject.toml`` but are not installed in this
environment. This module therefore implements the contract as plain,
framework-agnostic dataclasses plus a manual validator instead of
``pydantic.BaseModel`` subclasses. Nothing here is conceptually
FastAPI/pydantic-specific -- once those dependencies are installed (a
later Phase 5 step), this becomes a mechanical translation to
``BaseModel`` fields + validators with the same field names and
validation rules, not a redesign.

Feature names are imported directly from
``ml.stentguard_ml.features.loader.MODEL_FEATURE_COLUMNS`` -- never
hand-duplicated -- so this contract can never silently drift from the
Phase 4 model's own approved schema. Class labels are imported from
``simulation.stentguard_sim.scenarios.SEVERITY_CLASSES`` for the same
reason.

Terminology note (Section 21's own explicit caveat, repeated here
because this is the field a UI will eventually surface verbatim):
``confidence`` is the frozen model's own ``predict_proba`` value for
the predicted class. It is a *model confidence* score, never a
diagnostic probability, never a claim of medical certainty, and the
prediction itself is never a medical diagnosis. No calibration
transform is applied here -- ``ml.stentguard_ml.evaluation.calibration``
provides diagnostic reliability curves/Brier scores for a *separate,
train-only analysis model* on the validation split (Phase 4 Step 9);
it does not expose a reusable "apply calibration correction to
predict_proba" function, so none is invented here.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from datasets.stentguard_datasets.schema import LEAKAGE_COLUMNS
from ml.stentguard_ml.features.loader import BOOKKEEPING_COLUMNS, MODEL_FEATURE_COLUMNS
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES

# Canonical class order, reused (never re-declared) exactly as
# ml.stentguard_ml.evaluation.metrics/calibration already do.
CANONICAL_CLASS_LABELS: tuple[str, ...] = tuple(SEVERITY_CLASSES)

# Phase 10 Step 2 (Section 6/38's own requirement -- "must appear in ...
# API responses that carry a prediction", previously unmet: see
# docs/limitations.md's now-resolved "prediction-carrying API responses
# do not carry an explicit disclaimer field" entry). Single canonical
# source of truth for every prediction-bearing response field, adapted
# (not newly invented) from this project's own already-approved
# wording: `backend.app.main`'s FastAPI app `description` ("ML
# predictions are a synthetic, physics-simulator-trained classification
# signal -- never a diagnosis. Confidence values are a model confidence
# signal, never a diagnostic probability") and `MLPredictResponse
# .confidence`'s own Field description ("never a diagnostic
# probability, a claim of medical certainty, or a medical diagnosis").
# Both `backend.app.api.ml.MLPredictResponse` and
# `backend.app.schemas.simulation.MLPredictionFrame` import this same
# constant as their `disclaimer` field's default -- neither module may
# hard-code its own copy of this string.
NON_CLINICAL_DISCLAIMER: str = (
    "Not a medical device. This is a synthetic, physics-simulator-trained "
    "classification signal, never a diagnosis. Confidence is a model "
    "confidence signal, never a diagnostic probability or a claim of "
    "medical certainty."
)


class InferenceRequestError(ValueError):
    """Raised when an inference request payload fails validation.

    ``code`` is a stable machine-readable reason (not derived from the
    human-readable message) a future FastAPI exception handler can map
    to an HTTP status -- every code below maps to 422 Unprocessable
    Entity, since all of them describe a structurally invalid request
    body, never a server-side failure.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class InferenceRequest:
    """One validated feature window, ready for the frozen model.

    ``features`` holds exactly the 17 ``MODEL_FEATURE_COLUMNS`` values,
    already reordered into canonical order by
    ``validate_inference_request`` -- never a raw dict a caller could
    accidentally pass through unordered.
    """

    features: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.features) != len(MODEL_FEATURE_COLUMNS):
            raise ValueError(
                f"InferenceRequest.features must have exactly "
                f"{len(MODEL_FEATURE_COLUMNS)} values, got {len(self.features)}"
            )

    def as_ordered_row(self) -> list[list[float]]:
        """A single-row 2D matrix -- the shape sklearn's
        ``.predict``/``.predict_proba`` expect."""
        return [list(self.features)]


@dataclass(frozen=True)
class InferenceResponse:
    """``flow_state`` is one of the four canonical severity classes.
    ``confidence`` is the frozen model's own ``predict_proba`` value
    for that class -- see the module docstring's terminology note.
    ``model_version`` identifies which persisted artifact
    (``models/<model_version>/``) produced this prediction.
    """

    flow_state: str
    confidence: float
    model_version: str


def validate_inference_request(payload: Mapping[str, Any]) -> InferenceRequest:
    """Validate a raw ``{feature_name: value}`` mapping against the
    canonical Phase 4 schema and return an ``InferenceRequest`` with
    values in ``MODEL_FEATURE_COLUMNS`` order.

    Raises ``InferenceRequestError`` -- never silently drops, reorders,
    substitutes a default for, or coerces an invalid value -- on:

    - the payload not being a mapping (``code="invalid_payload"``)
    - missing required feature(s) (``code="missing_features"``)
    - unknown/extra key(s) not in the approved 17-feature schema
      (``code="unknown_features"``), diagnosed more specifically as
      ``code="leakage_feature"``/``code="bookkeeping_feature"`` when the
      unknown key is a known leakage/bookkeeping column -- the same
      "most specific check first" convention
      ``ml.stentguard_ml.evaluation.importance``/``calibration`` use
    - a non-numeric value, e.g. a string/bool/list/None
      (``code="non_numeric_feature"``)
    - a NaN value (``code="nan_feature"``)
    - an infinite value (``code="infinite_feature"``)

    This also structurally enforces the exact feature count: any
    payload with fewer than 17 keys trips the missing-feature check,
    any payload with more than 17 keys trips the unknown-feature
    check, so a caller can never smuggle in a 16- or 18-feature vector.
    """
    if not isinstance(payload, Mapping):
        raise InferenceRequestError(
            "invalid_payload", "request body must be a JSON object of feature_name -> value"
        )

    provided = set(payload)
    canonical = set(MODEL_FEATURE_COLUMNS)

    missing = canonical - provided
    if missing:
        raise InferenceRequestError(
            "missing_features", f"missing required feature(s): {sorted(missing)}"
        )

    unknown = provided - canonical
    if unknown:
        leaked = unknown & set(LEAKAGE_COLUMNS)
        if leaked:
            raise InferenceRequestError(
                "leakage_feature",
                f"leakage column(s) are not valid inference inputs: {sorted(leaked)}",
            )
        bookkeeping = unknown & set(BOOKKEEPING_COLUMNS)
        if bookkeeping:
            raise InferenceRequestError(
                "bookkeeping_feature",
                f"bookkeeping column(s) are not valid inference inputs: {sorted(bookkeeping)}",
            )
        raise InferenceRequestError(
            "unknown_features",
            f"unknown feature(s) not in the approved 17-feature schema: {sorted(unknown)}",
        )

    values: list[float] = []
    for name in MODEL_FEATURE_COLUMNS:
        raw = payload[name]
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise InferenceRequestError(
                "non_numeric_feature",
                f"feature {name!r} must be a number, got {type(raw).__name__}",
            )
        value = float(raw)
        if math.isnan(value):
            raise InferenceRequestError("nan_feature", f"feature {name!r} must not be NaN")
        if math.isinf(value):
            raise InferenceRequestError("infinite_feature", f"feature {name!r} must not be infinite")
        values.append(value)

    return InferenceRequest(features=tuple(values))
