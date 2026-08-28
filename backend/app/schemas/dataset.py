"""Dataset-information response contract for ``GET /datasets`` (Phase
5 Step 4; Section 26: "Dataset metadata (version, size, class
balance)").

Wraps the already-persisted Phase 3 dataset-generation experiment
record (Section 30, written once by ``scripts/generate_dataset.py``'s
own ``write_dataset()``) -- reused directly, never re-derived or
hand-duplicated. This module contains no dataset-loading or
class-balance-computation logic: ``DatasetInfo.from_experiment_record``
is a pure, read-only transform over an already-loaded record dict.

Deliberately excludes the record's ``artifacts`` field (filesystem
paths to ``raw.parquet``/``features.parquet``/``metadata.json``) --
the same "no filesystem paths in an API response" rule Step 3 applied
to the model manifest.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DatasetInfo(BaseModel):
    """Read-only summary of the dataset the currently-served model was
    trained against."""

    dataset_version: str = Field(
        ..., description="The dataset version identifier.", examples=["0.1.0"]
    )
    size: str = Field(
        ..., description="The dataset size preset used for generation.", examples=["medium"]
    )
    class_balance: dict[str, int] = Field(
        ...,
        description=(
            "Number of simulation runs per canonical severity class "
            "(healthy/mild/moderate/severe) in this dataset."
        ),
        examples=[{"healthy": 69, "mild": 75, "moderate": 66, "severe": 70}],
    )
    total_runs: int = Field(..., description="Total number of simulation runs in the dataset.")
    feature_rows: int = Field(
        ..., description="Total number of windowed feature rows extracted from the dataset."
    )
    split_case_counts: dict[str, int] = Field(
        ...,
        description="Number of cases assigned to each of the train/val/test splits.",
        examples=[{"train": 167, "val": 37, "test": 36}],
    )
    sim_engine_version: str = Field(
        ..., description="Version of the physics simulator that generated this dataset."
    )
    generator_version: str = Field(
        ..., description="Version of the dataset-generation pipeline used."
    )
    created_at: str = Field(..., description="When this dataset was generated (ISO-8601, UTC).")

    @classmethod
    def from_experiment_record(cls, record: dict[str, Any]) -> "DatasetInfo":
        """Pure, read-only transform -- never regenerates, resplits, or
        otherwise touches anything beyond the already-in-memory
        `record` dict passed in (itself read from the already-persisted
        Phase 3 experiment manifest.json, never recomputed)."""
        return cls(
            dataset_version=record["dataset_version"],
            size=record["size"],
            class_balance=dict(record["severity_distribution"]),
            total_runs=record["counts"]["total_runs"],
            feature_rows=record["counts"]["feature_rows"],
            split_case_counts=dict(record["split_case_counts"]),
            sim_engine_version=record["sim_engine_version"],
            generator_version=record["generator_version"],
            created_at=record["created_at"],
        )


class DatasetsResponse(BaseModel):
    """``GET /datasets``'s top-level response: a list of dataset(s)
    relevant to this backend.

    Currently always exactly one entry -- the dataset the single
    process-wide production model (Step 1's ``get_inference_service()``
    singleton) was actually trained against -- derived from that
    model's own manifest, never a filesystem scan of ``experiments/``
    for arbitrary dataset-generation records. Mirrors
    ``ModelsResponse``'s identical single-entry-list design decision
    (see Phase 5 Step 3's report) for the same reason: reporting
    exactly what's actually in use, not whatever else happens to exist
    on disk.
    """

    datasets: list[DatasetInfo]
