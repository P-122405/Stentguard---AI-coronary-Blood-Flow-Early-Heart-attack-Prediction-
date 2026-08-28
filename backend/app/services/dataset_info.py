"""Dataset-information service (Phase 5 Step 4; Section 26: ``GET
/datasets`` "Dataset metadata (version, size, class balance)").

Reads the already-persisted Phase 3 dataset-generation experiment
record (Section 30; written once by ``scripts/generate_dataset.py``'s
own ``write_dataset()``, never touched here) via
``ml.stentguard_ml.experiment_record.load_experiment_manifest`` --
reused directly, not reimplemented. No dataset file
(``features.parquet``/``metadata.json``) is ever read, and no
class-balance/split-count computation happens in this module: every
number in the resulting record was already computed once by Phase 3
and is only read back -- the same "read the already-frozen record,
never recompute" principle Steps 1-3 already established for the ML
model.

The dataset experiment id is derived from the SAME model manifest
``InferenceService`` already has loaded in memory
(``manifest.dataset_provenance``), using the identical
``f"exp_{dataset_version}_{generation_slug}"`` naming convention
``ml.stentguard_ml.experiment_record``, ``ml.stentguard_ml.persistence``,
and ``scripts/generate_dataset.py`` already each independently
document and apply -- this module does the same, rather than importing
``experiment_record.py``'s own private, model-manifest-specific
``_dataset_experiment_ref`` helper across a package boundary. Deriving
it this way (instead of a hardcoded id) means this stays correct if
the served model is ever retrained against a different dataset --
while still never touching a training/dataset-generation function
itself, and never computing a *new* dataset_version -- only reading
whichever one the already-persisted model manifest already names.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.app.services.inference import InferenceService
from ml.stentguard_ml.experiment_record import load_experiment_manifest


def _dataset_experiment_id(service: InferenceService) -> str:
    provenance = service.manifest.dataset_provenance
    dataset_version = provenance["dataset_version"]
    generation_slug = Path(provenance["features_parquet_path"]).parent.name
    return f"exp_{dataset_version}_{generation_slug}"


def read_served_dataset_record(service: InferenceService) -> dict[str, Any]:
    """Read-only: reads the Phase 3 dataset-generation experiment
    manifest.json for the dataset the currently-served model was
    trained against. Never writes, never regenerates, never touches
    features.parquet/metadata.json, never reloads or refits the model.
    Raises FileNotFoundError (via `load_experiment_manifest`, reused
    as-is) if the referenced record is missing.
    """
    experiment_id = _dataset_experiment_id(service)
    return load_experiment_manifest(experiment_id)
