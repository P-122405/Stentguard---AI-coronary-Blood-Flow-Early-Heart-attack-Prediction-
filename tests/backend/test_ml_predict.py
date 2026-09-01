"""Tests for POST /ml/predict (Phase 5 Step 2: the FastAPI inference
endpoint wiring Step 1's contract/service into the app).

Uses FastAPI's TestClient (httpx under the hood) against the real
`backend.app.main.app` -- no mock HTTP layer. The underlying model is
the real persisted `models/random_forest_v1/` artifact, loaded
read-only through the existing service/persistence layer (never
mutated by anything in this file). Controlled synthetic feature
payloads only -- never the real dataset/test split.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import RandomForestClassifier

import backend.app.api.ml as ml_router_module
import backend.app.services.inference as service_module
from backend.app.main import app
from backend.app.schemas.inference import CANONICAL_CLASS_LABELS, NON_CLINICAL_DISCLAIMER
from backend.app.services.inference import (
    InferenceService,
    get_inference_service,
    reset_inference_service_cache,
)
from datasets.stentguard_datasets.schema import LEAKAGE_COLUMNS
from ml.stentguard_ml.features.loader import BOOKKEEPING_COLUMNS, MODEL_FEATURE_COLUMNS
from ml.stentguard_ml.persistence import DEFAULT_MODEL_VERSION

from tests.backend.test_inference_schema import _valid_payload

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


def _post_raw(client: TestClient, payload: dict) -> "httpx.Response":  # type: ignore[name-defined]
    """POST with manually-serialized JSON (allow_nan=True) -- httpx's
    own `json=` kwarg refuses to encode NaN/Infinity client-side
    (`ValueError: Out of range float values are not JSON compliant`),
    so this bypasses that to exercise the server's own NaN/Infinity
    handling."""
    body = json.dumps(payload, allow_nan=True).encode()
    return client.post("/ml/predict", content=body, headers={"content-type": "application/json"})


# --------------------------------------------------------------------------
# 1. Endpoint exists.
# --------------------------------------------------------------------------


def test_predict_endpoint_exists(client):
    response = client.post("/ml/predict", json=_valid_payload())
    assert response.status_code != 404


# --------------------------------------------------------------------------
# 2/3/4/5/6. Valid request -> 200, correct field set, correct value ranges.
# --------------------------------------------------------------------------


def test_valid_request_returns_200(client):
    response = client.post("/ml/predict", json=_valid_payload())
    assert response.status_code == 200


def test_response_contains_exactly_the_expected_core_fields(client):
    response = client.post("/ml/predict", json=_valid_payload())
    body = response.json()
    assert set(body.keys()) == {"flow_state", "confidence", "model_version", "disclaimer"}


def test_flow_state_is_one_of_the_four_canonical_labels(client):
    body = client.post("/ml/predict", json=_valid_payload()).json()
    assert body["flow_state"] in {"healthy", "mild", "moderate", "severe"}
    assert body["flow_state"] in CANONICAL_CLASS_LABELS


def test_confidence_is_finite_and_in_unit_interval(client):
    body = client.post("/ml/predict", json=_valid_payload()).json()
    assert isinstance(body["confidence"], float)
    assert 0.0 <= body["confidence"] <= 1.0


def test_model_version_is_the_canonical_production_version(client):
    body = client.post("/ml/predict", json=_valid_payload()).json()
    assert body["model_version"] == "random_forest_v1" == DEFAULT_MODEL_VERSION


# --------------------------------------------------------------------------
# Phase 10 Step 2: the non-clinical disclaimer (Section 6/38's own
# requirement -- "must appear in ... API responses that carry a
# prediction"). See tests/backend/test_simulation_stream.py's own
# `test_ml_prediction_disclaimer_matches_the_canonical_rest_disclaimer`
# for the cross-surface (WS-vs-REST) equality check.
# --------------------------------------------------------------------------


def test_disclaimer_field_is_present(client):
    body = client.post("/ml/predict", json=_valid_payload()).json()
    assert "disclaimer" in body


def test_disclaimer_is_a_non_empty_string(client):
    body = client.post("/ml/predict", json=_valid_payload()).json()
    assert isinstance(body["disclaimer"], str)
    assert body["disclaimer"] != ""


def test_disclaimer_exactly_equals_the_canonical_constant(client):
    body = client.post("/ml/predict", json=_valid_payload()).json()
    assert body["disclaimer"] == NON_CLINICAL_DISCLAIMER


# --------------------------------------------------------------------------
# 7/8. Deterministic; feature order in JSON does not affect prediction.
# --------------------------------------------------------------------------


def test_same_input_produces_deterministic_output(client):
    payload = _valid_payload()
    first = client.post("/ml/predict", json=payload).json()
    second = client.post("/ml/predict", json=payload).json()
    assert first == second


def test_feature_order_does_not_affect_prediction(client):
    payload = _valid_payload()
    shuffled = dict(reversed(list(payload.items())))
    assert list(shuffled) != list(payload)

    first = client.post("/ml/predict", json=payload).json()
    second = client.post("/ml/predict", json=shuffled).json()
    assert first == second


# --------------------------------------------------------------------------
# 9/10. Missing / unknown feature -> 4xx.
# --------------------------------------------------------------------------


def test_missing_feature_returns_4xx(client):
    payload = _valid_payload()
    del payload["heart_rate_bpm"]
    response = client.post("/ml/predict", json=payload)
    assert 400 <= response.status_code < 500
    assert response.json()["error"]["code"] == "missing_features"


def test_unknown_feature_returns_4xx(client):
    payload = _valid_payload()
    payload["totally_made_up_feature"] = 1.0
    response = client.post("/ml/predict", json=payload)
    assert 400 <= response.status_code < 500
    assert response.json()["error"]["code"] == "unknown_features"


# --------------------------------------------------------------------------
# 11/12. Leakage / bookkeeping feature -> 4xx with the stable code.
# --------------------------------------------------------------------------


def test_leakage_feature_returns_4xx_with_stable_code(client):
    payload = _valid_payload()
    payload[LEAKAGE_COLUMNS[0]] = 42.0
    response = client.post("/ml/predict", json=payload)
    assert 400 <= response.status_code < 500
    assert response.json()["error"]["code"] == "leakage_feature"


def test_bookkeeping_feature_returns_4xx_with_stable_code(client):
    payload = _valid_payload()
    payload[BOOKKEEPING_COLUMNS[0]] = "run-abc-123"
    response = client.post("/ml/predict", json=payload)
    assert 400 <= response.status_code < 500
    assert response.json()["error"]["code"] == "bookkeeping_feature"


# --------------------------------------------------------------------------
# 13/14/15. bool / None / string value -> 4xx.
# --------------------------------------------------------------------------


def test_bool_value_returns_4xx(client):
    payload = _valid_payload()
    payload["heart_rate_bpm"] = True
    response = client.post("/ml/predict", json=payload)
    assert 400 <= response.status_code < 500
    assert response.json()["error"]["code"] == "non_numeric_feature"


def test_none_value_returns_4xx(client):
    payload = _valid_payload()
    payload["heart_rate_bpm"] = None
    response = client.post("/ml/predict", json=payload)
    assert 400 <= response.status_code < 500
    assert response.json()["error"]["code"] == "non_numeric_feature"


def test_string_value_returns_4xx(client):
    payload = _valid_payload()
    payload["heart_rate_bpm"] = "seventy-two"
    response = client.post("/ml/predict", json=payload)
    assert 400 <= response.status_code < 500
    assert response.json()["error"]["code"] == "non_numeric_feature"


# --------------------------------------------------------------------------
# 16/17. NaN / infinity -> 4xx.
# --------------------------------------------------------------------------


def test_nan_value_returns_4xx(client):
    payload = _valid_payload()
    payload["pressure_mean"] = float("nan")
    response = _post_raw(client, payload)
    assert 400 <= response.status_code < 500
    assert response.json()["error"]["code"] == "nan_feature"


def test_infinity_value_returns_4xx(client):
    payload = _valid_payload()
    payload["pressure_mean"] = float("inf")
    response = _post_raw(client, payload)
    assert 400 <= response.status_code < 500
    assert response.json()["error"]["code"] == "infinite_feature"


def test_negative_infinity_value_returns_4xx(client):
    payload = _valid_payload()
    payload["pressure_mean"] = float("-inf")
    response = _post_raw(client, payload)
    assert 400 <= response.status_code < 500
    assert response.json()["error"]["code"] == "infinite_feature"


# --------------------------------------------------------------------------
# 18. Malformed JSON -> 4xx.
# --------------------------------------------------------------------------


def test_malformed_json_returns_4xx(client):
    response = client.post(
        "/ml/predict",
        content=b"{not valid json at all",
        headers={"content-type": "application/json"},
    )
    assert 400 <= response.status_code < 500


def test_non_object_json_body_returns_4xx(client):
    response = client.post("/ml/predict", json=[1.0] * 17)
    assert 400 <= response.status_code < 500


# --------------------------------------------------------------------------
# 19. Model loaded through the existing inference service/persistence layer.
# --------------------------------------------------------------------------


def test_prediction_uses_persistence_load_model(client, monkeypatch):
    import ml.stentguard_ml.persistence as persistence_module

    calls = []
    real_load_model = persistence_module.load_model

    def _spy(*args, **kwargs):
        calls.append((args, kwargs))
        return real_load_model(*args, **kwargs)

    monkeypatch.setattr(service_module, "load_model", _spy)
    response = client.post("/ml/predict", json=_valid_payload())
    assert response.status_code == 200
    assert len(calls) == 1
    assert calls[0][0][0] == DEFAULT_MODEL_VERSION


def test_route_module_never_imports_joblib_directly():
    assert not hasattr(ml_router_module, "joblib"), (
        "backend.app.api.ml must never import joblib directly -- model loading "
        "belongs entirely to ml.stentguard_ml.persistence.load_model, via the "
        "Step 1 service layer"
    )


# --------------------------------------------------------------------------
# 20. Endpoint does NOT train/refit a model.
# --------------------------------------------------------------------------


def test_predict_endpoint_never_calls_fit(client, monkeypatch):
    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("POST /ml/predict must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)
    response = client.post("/ml/predict", json=_valid_payload())
    assert response.status_code == 200


# --------------------------------------------------------------------------
# 21/22. Endpoint does NOT load a dataset or access train/val/test splits.
# --------------------------------------------------------------------------


def test_predict_endpoint_never_calls_the_dataset_loader(client, monkeypatch):
    import ml.stentguard_ml.features.loader as loader_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("POST /ml/predict must never read a dataset split")

    monkeypatch.setattr(loader_module, "load_medium_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "load_ml_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "build_ml_dataset", _forbidden)

    response = client.post("/ml/predict", json=_valid_payload())
    assert response.status_code == 200


def test_predict_endpoint_does_not_modify_persisted_dataset_artifacts(client):
    from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON

    before_features = _sha256_of(DEFAULT_FEATURES_PARQUET)
    before_metadata = _sha256_of(DEFAULT_METADATA_JSON)

    client.post("/ml/predict", json=_valid_payload())

    assert _sha256_of(DEFAULT_FEATURES_PARQUET) == before_features
    assert _sha256_of(DEFAULT_METADATA_JSON) == before_metadata


# --------------------------------------------------------------------------
# 23. Endpoint does NOT call model selection.
# --------------------------------------------------------------------------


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
                f"{module.__name__} must never bind {name!r} -- inference never "
                "trains, selects, or refits a model"
            )


# --------------------------------------------------------------------------
# 24. Endpoint does NOT call calibration.
# --------------------------------------------------------------------------


def test_route_and_service_modules_never_bind_a_calibration_symbol():
    forbidden = ("analyze_random_forest_calibration", "analyze_random_forest_importance")
    for module in (ml_router_module, service_module):
        for name in forbidden:
            assert not hasattr(module, name), (
                f"{module.__name__} must never bind {name!r} -- inference never "
                "recomputes calibration/importance"
            )


# --------------------------------------------------------------------------
# 25/26. Endpoint does NOT modify the persisted model artifact or the
# experiment record.
# --------------------------------------------------------------------------


def test_predict_endpoint_does_not_modify_the_persisted_model_artifact(client):
    model_path = _REPO_ROOT / "models" / "random_forest_v1" / "model.joblib"
    manifest_path = _REPO_ROOT / "models" / "random_forest_v1" / "manifest.json"
    before_model = _sha256_of(model_path)
    before_manifest = _sha256_of(manifest_path)

    for _ in range(3):
        client.post("/ml/predict", json=_valid_payload())

    assert _sha256_of(model_path) == before_model
    assert _sha256_of(manifest_path) == before_manifest


def test_predict_endpoint_does_not_modify_the_experiment_record(client):
    exp_manifest = _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "manifest.json"
    exp_metrics = _REPO_ROOT / "experiments" / "exp_0.1.0_random_forest_v1" / "metrics.json"
    before_manifest = _sha256_of(exp_manifest)
    before_metrics = _sha256_of(exp_metrics)

    client.post("/ml/predict", json=_valid_payload())

    assert _sha256_of(exp_manifest) == before_manifest
    assert _sha256_of(exp_metrics) == before_metrics


# --------------------------------------------------------------------------
# 27. model_version is propagated from the loaded service, not hardcoded.
# --------------------------------------------------------------------------


def test_model_version_is_read_from_the_loaded_service_not_hardcoded(client):
    # FastAPI's Depends(get_inference_service) captured the function
    # object itself at route-definition time, so overriding via
    # app.dependency_overrides (the standard FastAPI mechanism) is what
    # actually takes effect here -- monkeypatching the name in
    # ml_router_module's namespace would be a no-op.
    real_service = get_inference_service()
    fake_manifest_model_version = "a-completely-different-fake-version"

    class _FakeManifest:
        def __getattr__(self, item):
            return getattr(real_service.manifest, item)

        model_version = fake_manifest_model_version

    fake_service = InferenceService(model=real_service.model, manifest=_FakeManifest())
    app.dependency_overrides[get_inference_service] = lambda: fake_service
    try:
        response = client.post("/ml/predict", json=_valid_payload())
        assert response.status_code == 200
        assert response.json()["model_version"] == fake_manifest_model_version
    finally:
        app.dependency_overrides.clear()


# --------------------------------------------------------------------------
# 28. OpenAPI contains POST /ml/predict.
# --------------------------------------------------------------------------


def test_openapi_contains_post_ml_predict(client):
    openapi = client.get("/openapi.json").json()
    assert "/ml/predict" in openapi["paths"]
    assert "post" in openapi["paths"]["/ml/predict"]


def test_openapi_request_schema_lists_all_17_canonical_features(client):
    openapi = client.get("/openapi.json").json()
    schema = openapi["paths"]["/ml/predict"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert set(schema["properties"]) == set(MODEL_FEATURE_COLUMNS)
    assert set(schema["required"]) == set(MODEL_FEATURE_COLUMNS)


def test_openapi_response_schema_documents_confidence_as_non_diagnostic(client):
    openapi = client.get("/openapi.json").json()
    schemas = openapi["components"]["schemas"]
    response_schema = schemas["MLPredictResponse"]
    confidence_description = response_schema["properties"]["confidence"]["description"].lower()
    assert "diagnostic probability" in confidence_description or "not a diagnostic" in confidence_description
    assert "confidence" in confidence_description


def test_openapi_description_mentions_confidence_is_not_diagnostic(client):
    openapi = client.get("/openapi.json").json()
    endpoint_description = openapi["paths"]["/ml/predict"]["post"]["description"].lower()
    assert "diagnostic probability" in endpoint_description


def test_openapi_response_schema_documents_the_disclaimer_field(client):
    openapi = client.get("/openapi.json").json()
    response_schema = openapi["components"]["schemas"]["MLPredictResponse"]
    assert "disclaimer" in response_schema["properties"]
    assert response_schema["properties"]["disclaimer"]["type"] == "string"


# --------------------------------------------------------------------------
# 29. Error responses do not expose stack traces or internal filesystem paths.
# --------------------------------------------------------------------------


def test_validation_error_response_does_not_leak_internals(client):
    payload = _valid_payload()
    del payload["heart_rate_bpm"]
    response = client.post("/ml/predict", json=payload)
    body_text = response.text

    assert "Traceback" not in body_text
    assert str(_REPO_ROOT) not in body_text
    assert ".py\"" not in body_text
    assert "line " not in body_text


def test_unexpected_internal_error_does_not_leak_a_traceback(monkeypatch):
    def _boom(self, *args, **kwargs):
        raise RuntimeError("simulated unexpected internal failure with /some/secret/path")

    monkeypatch.setattr(InferenceService, "predict", _boom)
    # raise_server_exceptions=False: get the real HTTP response FastAPI's
    # own default exception handling produces, instead of the raw
    # exception propagating into the test process.
    with TestClient(app, raise_server_exceptions=False) as raw_client:
        response = raw_client.post("/ml/predict", json=_valid_payload())

    assert response.status_code == 500
    assert "Traceback" not in response.text
    assert "/some/secret/path" not in response.text
    assert str(_REPO_ROOT) not in response.text


# --------------------------------------------------------------------------
# Dependency injection / singleton behavior kept intact.
# --------------------------------------------------------------------------


def test_predict_does_not_reload_the_model_on_every_request(client, monkeypatch):
    calls = []
    real_load = service_module.load_inference_service

    def _spy(*args, **kwargs):
        calls.append(1)
        return real_load(*args, **kwargs)

    monkeypatch.setattr(service_module, "load_inference_service", _spy)
    for _ in range(5):
        client.post("/ml/predict", json=_valid_payload())
    assert len(calls) == 1
