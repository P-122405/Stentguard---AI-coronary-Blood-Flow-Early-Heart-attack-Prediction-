"""Health-check response contract for ``GET /health`` (Phase 5 Step 5;
Section 26: "Liveness/readiness").

Trivial by design: this module holds no business logic, reads no
files, and touches no dataset/model artifact. `model_service_loaded`
is a pure boolean already computed elsewhere
(``backend.app.services.inference.is_inference_service_loaded``) --
never recomputed or duplicated here.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Liveness: a 200 response with this body at all means the
    backend process is up and can handle HTTP requests. Readiness:
    ``model_service_loaded`` reports whether the frozen production
    model has already been loaded by a prior request -- checking it
    never itself triggers a load."""

    status: str = Field(
        ...,
        description="Always 'ok' if this endpoint could respond at all.",
        examples=["ok"],
    )
    model_service_loaded: bool = Field(
        ...,
        description=(
            "Whether the frozen Phase 4 model has already been loaded by a "
            "prior request. This is a read-only readiness signal -- checking "
            "it never loads, trains, refits, or otherwise touches the model, "
            "any dataset, or any artifact on disk."
        ),
        examples=[True],
    )
    model_error: str | None = Field(
        default=None,
        description=(
            "Why the frozen model could not be loaded at startup, or null when it is "
            "loaded. The text names the exception type and message, without the "
            "repository path."
        ),
        examples=[None],
    )
