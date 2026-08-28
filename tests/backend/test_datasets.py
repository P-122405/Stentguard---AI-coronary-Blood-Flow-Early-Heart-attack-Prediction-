"""Tests for GET /datasets (Phase 5 Step 4: dataset-information API;
Section 26: "Dataset metadata (version, size, class balance)").

Uses FastAPI's TestClient against the real `backend.app.main.app`. The
underlying data source is the real, already-persisted Phase 3
experiment record (`experiments/exp_0.1.0_medium_seed20260823/`),
read-only -- nothing in this file writes to, regenerates, or mutates
that record, the Phase 3 dataset artifacts, or the Phase 4 model
artifact.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier

import backend.app.api.datasets as datasets_router_module
import backend.app.services.dataset_info as dataset_info_module
import backend.app.services.inference as service_module
from backend.app.main import app
from backend.app.services.inference import get_inference_service, reset_inference_service_cache
from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS
from ml.stentguard_ml.persistence import DEFAULT_MODEL_VERSION

_REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _clear_singleton_cache():
    reset_inference_service_cache()
    yield
    reset_inference_service_cache()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _valid_predict_payload() -> dict:
    return {name: 1.0 for name in MODEL_FEATURE_COLUMNS}


# --------------------------------------------------------------------------
# Endpoint exists, returns 200, matches the documented schema.
# --------------------------------------------------------------------------


def test_datasets_endpoint_exists(client):
    response = client.get("/datasets")
    assert response.status_code != 404


def test_datasets_endpoint_returns_200(client):
    response = client.get("/datasets")
    assert response.status_code == 200


def test_response_has_a_datasets_list_with_one_entry(client):
    body = client.get("/datasets").json()
    assert set(body.keys()) == {"datasets"}
    assert isinstance(body["datasets"], list)
    assert len(body["datasets"]) == 1


def test_dataset_entry_has_exactly_the_expected_fields(client):
    entry = client.get("/datasets").json()["datasets"][0]
    assert set(entry.keys()) == {
        "dataset_version",
        "size",
        "class_balance",
        "total_runs",
        "feature_rows",
        "split_case_counts",
        "sim_engine_version",
        "generator_version",
        "created_at",
    }


# --------------------------------------------------------------------------
# Content matches the real, already-computed Phase 3 experiment record
# exactly (cross-checked against the record file directly, not
# hand-typed expected values).
# --------------------------------------------------------------------------


def test_dataset_version_and_size_match_the_real_experiment_record(client):
    import json

    real_record = json.loads(
        (_REPO_ROOT / "experiments" / "exp_0.1.0_medium_seed20260823" / "manifest.json").read_text()
    )
    entry = client.get("/datasets").json()["datasets"][0]
    assert entry["dataset_version"] == real_record["dataset_version"] == "0.1.0"
    assert entry["size"] == real_record["size"] == "medium"


def test_class_balance_matches_the_real_severity_distribution(client):
    import json

    real_record = json.loads(
        (_REPO_ROOT / "experiments" / "exp_0.1.0_medium_seed20260823" / "manifest.json").read_text()
    )
    entry = client.get("/datasets").json()["datasets"][0]
    assert entry["class_balance"] == real_record["severity_distribution"]
    assert set(entry["class_balance"]) == {"healthy", "mild", "moderate", "severe"}


def test_class_balance_totals_match_total_runs(client):
    entry = client.get("/datasets").json()["datasets"][0]
    assert sum(entry["class_balance"].values()) == entry["total_runs"]


def test_split_case_counts_and_run_counts_match_the_real_record(client):
    import json

    real_record = json.loads(
        (_REPO_ROOT / "experiments" / "exp_0.1.0_medium_seed20260823" / "manifest.json").read_text()
    )
    entry = client.get("/datasets").json()["datasets"][0]
    assert entry["total_runs"] == real_record["counts"]["total_runs"]
    assert entry["feature_rows"] == real_record["counts"]["feature_rows"]
    assert entry["split_case_counts"] == real_record["split_case_counts"]


def test_sim_engine_and_generator_versions_are_present(client):
    entry = client.get("/datasets").json()["datasets"][0]
    assert entry["sim_engine_version"]
    assert entry["generator_version"]
    assert entry["created_at"]


# --------------------------------------------------------------------------
# 9/10/11 (analogous to Step 3): no training/refitting/selection/calibration.
# --------------------------------------------------------------------------


def test_datasets_endpoint_never_calls_fit(client, monkeypatch):
    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("GET /datasets must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)
    response = client.get("/datasets")
    assert response.status_code == 200


def test_router_and_service_modules_never_bind_a_training_or_selection_symbol():
    forbidden = (
        "train_baseline",
        "train_random_forest",
        "train_gradient_boosting",
        "select_best_candidate",
        "refit_winner_on_train_and_val",
        "evaluate_refit_winner_on_test",
        "build_and_save_final_model",
        "generate_dataset",
        "write_dataset",
    )
    for module in (datasets_router_module, dataset_info_module):
        for name in forbidden:
            assert not hasattr(module, name), (
                f"{module.__name__} must never bind {name!r} -- dataset-info "
                "reporting never trains, selects, regenerates, or refits anything"
            )


def test_router_and_service_modules_never_bind_a_calibration_or_importance_symbol():
    forbidden = ("analyze_random_forest_calibration", "analyze_random_forest_importance")
    for module in (datasets_router_module, dataset_info_module):
        for name in forbidden:
            assert not hasattr(module, name), (
                f"{module.__name__} must never bind {name!r}"
            )


# --------------------------------------------------------------------------
# 12/13/14 (analogous): no dataset split access; never reads the raw
# dataset files, only the already-computed experiment record.
# --------------------------------------------------------------------------


def test_datasets_endpoint_never_calls_the_dataset_loader(client, monkeypatch):
    import ml.stentguard_ml.features.loader as loader_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("GET /datasets must never read a dataset split")

    monkeypatch.setattr(loader_module, "load_medium_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "load_ml_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "build_ml_dataset", _forbidden)

    response = client.get("/datasets")
    assert response.status_code == 200


def test_datasets_endpoint_does_not_read_features_parquet_or_metadata_json(client, monkeypatch):
    import ml.stentguard_ml.features.loader as loader_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("GET /datasets must never open features.parquet/metadata.json")

    monkeypatch.setattr(loader_module, "read_feature_records", _forbidden)
    monkeypatch.setattr(loader_module, "read_metadata_records", _forbidden)

    response = client.get("/datasets")
    assert response.status_code == 200


def test_datasets_endpoint_does_not_modify_persisted_dataset_artifacts(client):
    from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON

    before_features = _sha256_of(DEFAULT_FEATURES_PARQUET)
    before_metadata = _sha256_of(DEFAULT_METADATA_JSON)

    client.get("/datasets")

    assert _sha256_of(DEFAULT_FEATURES_PARQUET) == before_features
    assert _sha256_of(DEFAULT_METADATA_JSON) == before_metadata


# --------------------------------------------------------------------------
# 15/16 (analogous): does not modify the model artifact or any experiment
# record (dataset-generation OR model-training).
# --------------------------------------------------------------------------


def test_datasets_endpoint_does_not_modify_the_persisted_model_artifact(client):
    model_path = _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib"
    manifest_path = _REPO_ROOT / "models" / "random_forest_v1" / "manifest.json"
    before_model = _sha256_of(model_path)
    before_manifest = _sha256_of(manifest_path)

    for _ in range(3):
        client.get("/datasets")

    assert _sha256_of(model_path) == before_model
    assert _sha256_of(manifest_path) == before_manifest


def test_datasets_endpoint_does_not_modify_any_experiment_record(client):
    paths = [
        _REPO_ROOT / "experiments" / "exp_0.1.0_medium_seed20260823" / "manifest.json",
        _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "manifest.json",
        _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "metrics.json",
    ]
    before = {p: _sha256_of(p) for p in paths}

    client.get("/datasets")

    for path, digest_before in before.items():
        assert _sha256_of(path) == digest_before, f"{path} was modified"


# --------------------------------------------------------------------------
# 17/18 (analogous): no caller-controlled dataset/path selection.
# --------------------------------------------------------------------------


def test_endpoint_accepts_no_query_parameters_to_select_a_dataset(client):
    baseline = client.get("/datasets").json()
    with_bogus_params = client.get(
        "/datasets",
        params={"dataset_version": "9.9.9", "path": "/etc/passwd"},
    ).json()
    assert with_bogus_params == baseline
    assert with_bogus_params["datasets"][0]["dataset_version"] == "0.1.0"


def test_get_datasets_route_has_no_path_or_query_parameters(client):
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/datasets"]["get"]
    assert not operation.get("parameters")


# --------------------------------------------------------------------------
# 19 (analogous): deterministic across repeated requests.
# --------------------------------------------------------------------------


def test_repeated_requests_are_deterministic(client):
    first = client.get("/datasets").json()
    second = client.get("/datasets").json()
    assert first == second


# --------------------------------------------------------------------------
# 20/21 (analogous): OpenAPI verification (actually fetched).
# --------------------------------------------------------------------------


def test_openapi_contains_get_datasets(client):
    openapi = client.get("/openapi.json").json()
    assert "/datasets" in openapi["paths"]
    assert "get" in openapi["paths"]["/datasets"]


def test_openapi_documents_the_datasets_response_schema(client):
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/datasets"]["get"]
    response_schema_ref = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert response_schema_ref

    schemas = openapi["components"]["schemas"]
    assert "DatasetsResponse" in schemas
    assert "DatasetInfo" in schemas
    dataset_info_props = schemas["DatasetInfo"]["properties"]
    assert set(dataset_info_props) >= {
        "dataset_version",
        "size",
        "class_balance",
        "split_case_counts",
    }


def test_openapi_summary_and_description_are_present(client):
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/datasets"]["get"]
    assert operation["summary"]
    assert operation["description"]


# --------------------------------------------------------------------------
# 22 (analogous): no filesystem paths/secrets/internal stack traces exposed.
# --------------------------------------------------------------------------


def test_response_does_not_expose_filesystem_paths_or_internals(client):
    response_text = client.get("/datasets").text
    assert str(_REPO_ROOT) not in response_text
    assert "raw.parquet" not in response_text
    assert "features.parquet" not in response_text
    assert "metadata.json" not in response_text
    assert "Traceback" not in response_text


def test_response_does_not_expose_the_artifacts_paths_field(client):
    entry = client.get("/datasets").json()["datasets"][0]
    assert "artifacts" not in entry


def test_unexpected_internal_error_does_not_leak_a_traceback(monkeypatch):
    def _boom(*args, **kwargs):
        raise RuntimeError("simulated unexpected internal failure with /some/secret/path")

    # Patch where it's looked up: the route imported the name directly
    # (`from ...dataset_info import read_served_dataset_record`), so
    # its own module namespace holds a separate binding from
    # dataset_info_module's.
    monkeypatch.setattr(datasets_router_module, "read_served_dataset_record", _boom)
    with TestClient(app, raise_server_exceptions=False) as raw_client:
        response = raw_client.get("/datasets")

    assert response.status_code == 500
    assert "Traceback" not in response.text
    assert "/some/secret/path" not in response.text
    assert str(_REPO_ROOT) not in response.text


# --------------------------------------------------------------------------
# Dependency injection / no second model cache.
# --------------------------------------------------------------------------


def test_datasets_endpoint_reuses_the_predict_endpoint_singleton_not_a_second_load(client, monkeypatch):
    calls = []
    real_load = service_module.load_inference_service

    def _spy(*args, **kwargs):
        calls.append(1)
        return real_load(*args, **kwargs)

    monkeypatch.setattr(service_module, "load_inference_service", _spy)

    client.post("/ml/predict", json=_valid_predict_payload())
    client.get("/ml/models")
    client.get("/datasets")
    client.get("/datasets")

    assert len(calls) == 1


def test_datasets_endpoint_uses_the_same_service_instance_as_predict_and_models():
    reset_inference_service_cache()
    service_a = get_inference_service()
    service_b = get_inference_service()
    assert service_a is service_b


# --------------------------------------------------------------------------
# 23. Existing /ml/predict, /ml/models, and Step 1 tests remain green
# (spot-checked here directly; the full suites are also re-run separately).
# --------------------------------------------------------------------------


def test_ml_predict_still_works_after_adding_datasets_router(client):
    response = client.post("/ml/predict", json=_valid_predict_payload())
    assert response.status_code == 200
    body = response.json()
    assert body["model_version"] == "random_forest_v1" == DEFAULT_MODEL_VERSION


def test_ml_models_still_works_after_adding_datasets_router(client):
    response = client.get("/ml/models")
    assert response.status_code == 200
    assert response.json()["models"][0]["model_version"] == "random_forest_v1"


def test_openapi_still_contains_ml_predict_and_ml_models(client):
    openapi = client.get("/openapi.json").json()
    assert "/ml/predict" in openapi["paths"]
    assert "/ml/models" in openapi["paths"]
    assert "/datasets" in openapi["paths"]
