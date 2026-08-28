"""Model-information response contract for ``GET /ml/models`` (Phase 5
Step 3; Section 26: "List available model versions + evaluation
summaries").

Wraps the already-persisted Step 7 ``ModelManifest`` -- reused
directly, never re-derived or hand-duplicated. This module contains no
model-loading logic: ``ModelInfo.from_manifest`` is a pure, read-only
transform over an already-loaded
``ml.stentguard_ml.persistence.ModelManifest``.

Deliberately narrower than the full internal manifest: excludes
filesystem paths, content hashes, and the raw random_seed/candidate-
selection detail. ``ModelManifest.dataset_provenance`` carries
``features_parquet_path``/``metadata_json_path`` and sha256 hashes --
none of that is API-appropriate, per this step's explicit "do not
expose filesystem paths/absolute artifact locations" rule. Only
``dataset_provenance["dataset_version"]`` is surfaced, as a plain
version string identifying *which dataset produced this model* -- not
a pointer into the filesystem.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ml.stentguard_ml.persistence import ModelManifest


class ModelInfo(BaseModel):
    """Read-only summary of one served model version."""

    model_version: str = Field(
        ...,
        description="The persisted model version identifier.",
        examples=["random_forest_v1"],
    )
    model_type: str = Field(
        ..., description="The underlying model algorithm.", examples=["random_forest"]
    )
    dataset_version: str = Field(
        ...,
        description=(
            "The dataset version this model was trained against -- identifies "
            "the dataset, not a filesystem location."
        ),
        examples=["0.1.0"],
    )
    class_labels: list[str] = Field(
        ...,
        description=(
            "The canonical flow-state/severity classes this model predicts, "
            "in canonical order."
        ),
        examples=[["healthy", "mild", "moderate", "severe"]],
    )
    feature_names: list[str] = Field(
        ...,
        description=(
            "The approved model feature names, in the exact canonical order "
            "the model expects."
        ),
    )
    n_features: int = Field(..., description="Number of model input features.", examples=[17])
    hyperparameters: dict[str, Any] = Field(
        ..., description="The frozen, already-approved hyperparameters this model was trained with."
    )
    final_test_metrics: dict[str, Any] = Field(
        ...,
        description=(
            "The frozen Phase 4 Step 5 one-time test-split evaluation summary "
            "(accuracy, macro precision/recall/F1, confusion matrix) -- reported "
            "as-is, never recomputed by this endpoint."
        ),
    )
    software_versions: dict[str, str] = Field(
        ..., description="Key library versions the persisted model was built with."
    )
    created_at: str = Field(..., description="When this model artifact was persisted (ISO-8601, UTC).")

    @classmethod
    def from_manifest(cls, manifest: ModelManifest) -> "ModelInfo":
        """Pure, read-only transform -- never loads, refits, evaluates,
        or otherwise touches anything beyond the already-in-memory
        `manifest` passed in."""
        return cls(
            model_version=manifest.model_version,
            model_type=manifest.model_type,
            dataset_version=manifest.dataset_provenance["dataset_version"],
            class_labels=list(manifest.class_labels),
            feature_names=list(manifest.feature_names),
            n_features=manifest.n_features,
            hyperparameters=dict(manifest.hyperparameters),
            final_test_metrics=dict(manifest.final_test_metrics),
            software_versions={
                "scikit_learn": manifest.sklearn_version,
                "numpy": manifest.numpy_version,
                "joblib": manifest.joblib_version,
            },
            created_at=manifest.created_at,
        )


class ModelsResponse(BaseModel):
    """``GET /ml/models``'s top-level response: a list of available
    served model versions.

    Currently always exactly one entry -- the single process-wide
    production model this backend serves (Step 1's
    ``get_inference_service()`` singleton). There is deliberately no
    filesystem-scanning "discover every ``models/<version>/``
    directory" mechanism: that would let whatever happens to exist on
    disk influence what the API reports, and ``persistence.py`` itself
    has no "list all persisted versions" function to build on without
    inventing one. See the Phase 5 Step 3 report for this design
    decision.
    """

    models: list[ModelInfo]
