"""Dataset-information router (Phase 5 Step 4; Section 26: ``GET
/datasets`` "Dataset metadata (version, size, class balance)").

Wires ``backend.app.services.dataset_info``/``backend.app.schemas.dataset``
into a FastAPI route. Contains no dataset logic, no metadata-computation
logic, and no file-reading logic of its own -- everything below is
orchestration over the existing service.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.schemas.dataset import DatasetInfo, DatasetsResponse
from backend.app.services.dataset_info import read_served_dataset_record
from backend.app.services.inference import InferenceService, get_inference_service

router = APIRouter(tags=["datasets"])


@router.get(
    "/datasets",
    response_model=DatasetsResponse,
    summary="List dataset metadata",
    description=(
        "Informational only: reports version/size/class-balance metadata for "
        "the dataset the currently-served model was trained against, read "
        "directly from the already-persisted Phase 3 dataset-generation "
        "experiment record (Section 30). Never regenerates the dataset, never "
        "reads features.parquet/metadata.json, never recomputes class balance "
        "or split counts, and never trains, refits, or reloads the model."
    ),
)
def list_datasets(service: InferenceService = Depends(get_inference_service)) -> DatasetsResponse:
    """Reuses the exact same process-wide `InferenceService` singleton
    `POST /ml/predict`/`GET /ml/models` use (`Depends(get_inference_service)`
    -- no second model load, no second cache) purely to identify which
    dataset to report on; the dataset record itself is read fresh from
    disk each call (a small JSON file, not the model artifact -- no
    caching mechanism competing with the model's own singleton is
    introduced here).
    """
    record = read_served_dataset_record(service)
    return DatasetsResponse(datasets=[DatasetInfo.from_experiment_record(record)])
