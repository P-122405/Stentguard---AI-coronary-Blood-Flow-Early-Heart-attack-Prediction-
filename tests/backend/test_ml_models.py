"""Tests for GET /ml/models (Phase 5 Step 3: model-information API;
Section 26: "List available model versions + evaluation summaries").

Uses FastAPI's TestClient against the real `backend.app.main.app`. The
underlying model is the real persisted `models/random_forest_v1/`
artifact, read-only, via the exact same singleton service
`POST /ml/predict` uses -- nothing in this file writes to, retrains,
or mutates that artifact.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier

import backend.app.api.ml as ml_router_module
import backend.app.services.inference as service_module
from backend.app.main import app
from backend.app.schemas.inference import CANONICAL_CLASS_LABELS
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


# --------------------------------------------------------------------------
# 1/2. Endpoint exists, returns 200.
# --------------------------------------------------------------------------


def test_models_endpoint_exists(client):
    response = client.get("/ml/models")
    assert response.status_code != 404


def test_models_endpoint_returns_200(client):
    response = client.get("/ml/models")
    assert response.status_code == 200


# --------------------------------------------------------------------------
# 3. Response matches the documented schema.
# --------------------------------------------------------------------------


def test_response_has_a_models_list_with_one_entry(client):
    body = client.get("/ml/models").json()
    assert set(body.keys()) == {"models"}
    assert isinstance(body["models"], list)
    assert len(body["models"]) == 1


def test_model_entry_has_exactly_the_expected_fields(client):
    body = client.get("/ml/models").json()
    entry = body["models"][0]
    assert set(entry.keys()) == {
        "model_version",
        "model_type",
        "dataset_version",
        "class_labels",
        "feature_names",
        "n_features",
        "hyperparameters",
        "final_test_metrics",
        "software_versions",
        "created_at",
    }


# --------------------------------------------------------------------------
# 4/5. model_version / model_type identify the actual served model.
# --------------------------------------------------------------------------


def test_model_version_is_the_expected_served_version(client):
    entry = client.get("/ml/models").json()["models"][0]
    assert entry["model_version"] == "random_forest_v1" == DEFAULT_MODEL_VERSION


def test_model_type_identifies_random_forest(client):
    entry = client.get("/ml/models").json()["models"][0]
    assert entry["model_type"] == "random_forest"


def test_dataset_version_is_the_canonical_production_dataset(client):
    entry = client.get("/ml/models").json()["models"][0]
    assert entry["dataset_version"] == "0.1.0"


# --------------------------------------------------------------------------
# 6. Class labels are the canonical four, in canonical order.
# --------------------------------------------------------------------------


def test_class_labels_are_exactly_the_canonical_four(client):
    entry = client.get("/ml/models").json()["models"][0]
    assert entry["class_labels"] == ["healthy", "mild", "moderate", "severe"]
    assert entry["class_labels"] == list(CANONICAL_CLASS_LABELS)


# --------------------------------------------------------------------------
# 7/8. Feature metadata matches the canonical 17 features, canonical order.
# --------------------------------------------------------------------------


def test_feature_names_match_the_canonical_17_features(client):
    entry = client.get("/ml/models").json()["models"][0]
    assert entry["feature_names"] == list(MODEL_FEATURE_COLUMNS)
    assert entry["n_features"] == 17 == len(MODEL_FEATURE_COLUMNS)


def test_feature_order_is_canonical_not_alphabetized_or_reordered():
    from ml.stentguard_ml.persistence import load_model

    _, manifest = load_model(DEFAULT_MODEL_VERSION)
    assert tuple(manifest.feature_names) == MODEL_FEATURE_COLUMNS


# --------------------------------------------------------------------------
# Hyperparameters / evaluation summary match the frozen Step 4/5 values.
# --------------------------------------------------------------------------


def test_hyperparameters_match_the_frozen_step4_configuration(client):
    entry = client.get("/ml/models").json()["models"][0]
    hp = entry["hyperparameters"]
    assert hp["n_estimators"] == 300
    assert hp["random_state"] == 0
    assert hp["n_jobs"] == -1
    assert hp["class_weight"] == "balanced"


def test_final_test_metrics_match_the_frozen_step5_values(client):
    entry = client.get("/ml/models").json()["models"][0]
    metrics = entry["final_test_metrics"]
    assert metrics["accuracy"] == pytest.approx(0.9225, abs=0.001)
    assert metrics["macro_f1"] == pytest.approx(0.9242, abs=0.001)
    assert metrics["class_labels"] == ["healthy", "mild", "moderate", "severe"]


def test_software_versions_are_present_and_nonempty(client):
    entry = client.get("/ml/models").json()["models"][0]
    versions = entry["software_versions"]
    assert set(versions) == {"scikit_learn", "numpy", "joblib"}
    assert all(versions.values())


# --------------------------------------------------------------------------
# 9/10/11. No training, refitting, or model selection.
# --------------------------------------------------------------------------


def test_models_endpoint_never_calls_fit(client, monkeypatch):
    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("GET /ml/models must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)
    response = client.get("/ml/models")
    assert response.status_code == 200


def test_route_and_service_modules_never_bind_a_selection_or_training_symbol():
    forbidden = (
        "train_baseline",
        "train_random_forest",
        "train_gradient_boosting",
        "select_best_candidate",
        "refit_winner_on_train_and_val",
        "evaluate_refit_winner_on_test",
        "build_and_save_final_model",
    )
    for module in (ml_router_module, service_module):
        for name in forbidden:
            assert not hasattr(module, name), (
                f"{module.__name__} must never bind {name!r} -- model-info "
                "reporting never trains, selects, or refits a model"
            )


def test_route_and_service_modules_never_bind_a_calibration_or_importance_symbol():
    forbidden = ("analyze_random_forest_calibration", "analyze_random_forest_importance")
    for module in (ml_router_module, service_module):
        for name in forbidden:
            assert not hasattr(module, name), (
                f"{module.__name__} must never bind {name!r} -- model-info "
                "reporting never recomputes calibration/importance"
            )


# --------------------------------------------------------------------------
# 12/13/14. No access to train/validation/test data.
# --------------------------------------------------------------------------


def test_models_endpoint_never_calls_the_dataset_loader(client, monkeypatch):
    import ml.stentguard_ml.features.loader as loader_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("GET /ml/models must never read a dataset split")

    monkeypatch.setattr(loader_module, "load_medium_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "load_ml_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "build_ml_dataset", _forbidden)

    response = client.get("/ml/models")
    assert response.status_code == 200


def test_models_endpoint_does_not_modify_persisted_dataset_artifacts(client):
    from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON

    before_features = _sha256_of(DEFAULT_FEATURES_PARQUET)
    before_metadata = _sha256_of(DEFAULT_METADATA_JSON)

    client.get("/ml/models")

    assert _sha256_of(DEFAULT_FEATURES_PARQUET) == before_features
    assert _sha256_of(DEFAULT_METADATA_JSON) == before_metadata


# --------------------------------------------------------------------------
# 15/16. Does not modify the model artifact or the experiment record.
# --------------------------------------------------------------------------


def test_models_endpoint_does_not_modify_the_persisted_model_artifact(client):
    model_path = _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib"
    manifest_path = _REPO_ROOT / "models" / "random_forest_v1" / "manifest.json"
    before_model = _sha256_of(model_path)
    before_manifest = _sha256_of(manifest_path)

    for _ in range(3):
        client.get("/ml/models")

    assert _sha256_of(model_path) == before_model
    assert _sha256_of(manifest_path) == before_manifest


def test_models_endpoint_does_not_modify_the_experiment_record(client):
    exp_manifest = _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "manifest.json"
    exp_metrics = _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "metrics.json"
    before_manifest = _sha256_of(exp_manifest)
    before_metrics = _sha256_of(exp_metrics)

    client.get("/ml/models")

    assert _sha256_of(exp_manifest) == before_manifest
    assert _sha256_of(exp_metrics) == before_metrics


# --------------------------------------------------------------------------
# 17/18. No caller-controlled model path/version selection.
# --------------------------------------------------------------------------


def test_endpoint_accepts_no_query_parameters_to_select_a_model(client):
    # Passing an arbitrary version/path as a query param must have no
    # effect -- the endpoint has no such parameter at all, so FastAPI
    # simply ignores unrecognized query params; the response is
    # identical to the no-params call.
    baseline = client.get("/ml/models").json()
    with_bogus_params = client.get(
        "/ml/models",
        params={"model_version": "../../etc/passwd", "path": "/etc/passwd"},
    ).json()
    assert with_bogus_params == baseline
    assert with_bogus_params["models"][0]["model_version"] == "random_forest_v1"


def test_get_models_route_has_no_path_or_query_parameters(client):
    # Verified through the actual OpenAPI schema (FastAPI's internal
    # app.routes representation is version-specific and not a stable
    # thing to introspect directly): the operation declares no
    # `parameters` at all -- no path/query parameter exists for a
    # caller to influence which model gets loaded.
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/ml/models"]["get"]
    assert not operation.get("parameters")


# --------------------------------------------------------------------------
# 19. Repeated requests are deterministic.
# --------------------------------------------------------------------------


def test_repeated_requests_are_deterministic(client):
    first = client.get("/ml/models").json()
    second = client.get("/ml/models").json()
    assert first == second


# --------------------------------------------------------------------------
# 20/21. OpenAPI contains GET /ml/models, correctly documented.
# --------------------------------------------------------------------------


def test_openapi_contains_get_ml_models(client):
    openapi = client.get("/openapi.json").json()
    assert "/ml/models" in openapi["paths"]
    assert "get" in openapi["paths"]["/ml/models"]


def test_openapi_documents_the_models_response_schema(client):
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/ml/models"]["get"]
    response_schema_ref = operation["responses"]["200"]["content"]["application/json"]["schema"]
    assert response_schema_ref  # present and non-empty

    schemas = openapi["components"]["schemas"]
    assert "ModelsResponse" in schemas
    assert "ModelInfo" in schemas
    model_info_props = schemas["ModelInfo"]["properties"]
    assert set(model_info_props) >= {
        "model_version",
        "model_type",
        "dataset_version",
        "class_labels",
        "feature_names",
        "final_test_metrics",
    }


def test_openapi_summary_and_description_are_present(client):
    openapi = client.get("/openapi.json").json()
    operation = openapi["paths"]["/ml/models"]["get"]
    assert operation["summary"]
    assert operation["description"]


# --------------------------------------------------------------------------
# 22. No filesystem paths/secrets/internal stack traces exposed.
# --------------------------------------------------------------------------


def test_response_does_not_expose_filesystem_paths_or_internals(client):
    response_text = client.get("/ml/models").text
    assert str(_REPO_ROOT) not in response_text
    assert "features.parquet" not in response_text
    assert "metadata.json" not in response_text
    assert ".joblib" not in response_text
    assert "Traceback" not in response_text
    assert "sha256" not in response_text.lower()


def test_response_does_not_expose_a_random_seed_or_raw_provenance_hashes(client):
    entry = client.get("/ml/models").json()["models"][0]
    assert "random_seed" not in entry
    assert "dataset_provenance" not in entry
    assert "selection" not in entry


# --------------------------------------------------------------------------
# Dependency injection / singleton behavior kept intact.
# --------------------------------------------------------------------------


def test_models_endpoint_reuses_the_predict_endpoint_singleton_not_a_second_load(client, monkeypatch):
    calls = []
    real_load = service_module.load_inference_service

    def _spy(*args, **kwargs):
        calls.append(1)
        return real_load(*args, **kwargs)

    monkeypatch.setattr(service_module, "load_inference_service", _spy)

    client.post("/ml/predict", json={name: 1.0 for name in MODEL_FEATURE_COLUMNS})
    client.get("/ml/models")
    client.get("/ml/models")

    assert len(calls) == 1


def test_models_endpoint_uses_the_same_service_instance_as_predict():
    reset_inference_service_cache()
    service_a = get_inference_service()
    service_b = get_inference_service()
    assert service_a is service_b
