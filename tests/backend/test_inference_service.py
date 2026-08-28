"""Tests for backend/app/services/inference.py (Phase 5 Step 1: the ML
inference service wrapping the frozen Phase 4 Random Forest).

A module-scoped fixture loads the real persisted production artifact
(`models/random_forest_v1/`) once via `load_inference_service` -- this
is read-only against an already-frozen artifact (identical in spirit
to how tests/ml/test_persistence.py reloads the same artifact), so no
isolation/monkeypatching of MODELS_DIR is needed here: nothing in this
file writes to, retrains, or mutates that artifact.

Uses controlled synthetic feature payloads (see test_inference_schema.py's
`_valid_payload`), never the real dataset/test split.
"""
from __future__ import annotations

import math

import pytest
from sklearn.ensemble import RandomForestClassifier

from backend.app.schemas.inference import (
    CANONICAL_CLASS_LABELS,
    InferenceRequest,
    validate_inference_request,
)
from backend.app.services.inference import (
    PRODUCTION_DATASET_VERSION,
    InferenceService,
    get_inference_service,
    load_inference_service,
    reset_inference_service_cache,
)
from ml.stentguard_ml.features.loader import MODEL_FEATURE_COLUMNS
from ml.stentguard_ml.persistence import DEFAULT_MODEL_VERSION

from tests.backend.test_inference_schema import _valid_payload


@pytest.fixture(scope="module")
def service() -> InferenceService:
    return load_inference_service()


@pytest.fixture(scope="module")
def valid_request() -> InferenceRequest:
    return validate_inference_request(_valid_payload())


@pytest.fixture(autouse=True)
def _clear_singleton_cache():
    # The process-wide singleton (get_inference_service) must not leak
    # state between tests that specifically exercise it.
    reset_inference_service_cache()
    yield
    reset_inference_service_cache()


# --------------------------------------------------------------------------
# 1/2. Valid inference request succeeds; class is one of the canonical four.
# --------------------------------------------------------------------------


def test_predict_succeeds_on_a_valid_request(service, valid_request):
    response = service.predict(valid_request)
    assert response.flow_state in CANONICAL_CLASS_LABELS


def test_predicted_class_is_exactly_one_of_the_four_canonical_labels(service, valid_request):
    response = service.predict(valid_request)
    assert response.flow_state in {"healthy", "mild", "moderate", "severe"}


def test_confidence_is_a_finite_probability_in_unit_interval(service, valid_request):
    response = service.predict(valid_request)
    assert math.isfinite(response.confidence)
    assert 0.0 <= response.confidence <= 1.0


# --------------------------------------------------------------------------
# 14. Model version in response/service metadata is correct.
# --------------------------------------------------------------------------


def test_service_model_version_is_the_canonical_production_version(service):
    assert service.model_version == DEFAULT_MODEL_VERSION == "random_forest_v1"


def test_response_model_version_matches_the_service(service, valid_request):
    response = service.predict(valid_request)
    assert response.model_version == service.model_version == "random_forest_v1"


def test_service_manifest_dataset_version_is_the_canonical_production_dataset(service):
    assert service.manifest.dataset_provenance["dataset_version"] == PRODUCTION_DATASET_VERSION == "0.1.0"


def test_load_inference_service_rejects_a_mismatched_expected_dataset_version():
    with pytest.raises(ValueError, match="dataset_version"):
        load_inference_service(expected_dataset_version="9.9.9-does-not-exist")


def test_load_inference_service_accepts_the_correct_expected_dataset_version():
    service = load_inference_service(expected_dataset_version="0.1.0")
    assert service.model_version == "random_forest_v1"


# --------------------------------------------------------------------------
# 15. Deterministic for the same input.
# --------------------------------------------------------------------------


def test_prediction_is_deterministic_for_the_same_input(service, valid_request):
    first = service.predict(valid_request)
    second = service.predict(valid_request)
    assert first == second


def test_prediction_is_deterministic_across_independently_loaded_services(valid_request):
    service_a = load_inference_service()
    service_b = load_inference_service()
    assert service_a.predict(valid_request) == service_b.predict(valid_request)


# --------------------------------------------------------------------------
# 12. Canonical feature ordering reaches the model correctly (predictions
# for a reordered-then-revalidated payload match the original).
# --------------------------------------------------------------------------


def test_prediction_matches_regardless_of_original_payload_key_order(service):
    payload = _valid_payload()
    shuffled = dict(reversed(list(payload.items())))
    request_a = validate_inference_request(payload)
    request_b = validate_inference_request(shuffled)
    assert service.predict(request_a) == service.predict(request_b)


# --------------------------------------------------------------------------
# 13/17. Persisted Random Forest is loaded/used -- never retrained, no
# training function is ever called during load or predict.
# --------------------------------------------------------------------------


def test_load_inference_service_uses_persistence_load_model_not_joblib_directly(monkeypatch):
    import backend.app.services.inference as service_module
    import ml.stentguard_ml.persistence as persistence_module

    assert not hasattr(service_module, "joblib"), (
        "backend.app.services.inference must never import joblib directly -- "
        "model loading belongs entirely to ml.stentguard_ml.persistence.load_model"
    )

    calls = []
    real_load_model = persistence_module.load_model

    def _spy(*args, **kwargs):
        calls.append((args, kwargs))
        return real_load_model(*args, **kwargs)

    monkeypatch.setattr(service_module, "load_model", _spy)
    load_inference_service()
    assert len(calls) == 1
    assert calls[0][0][0] == DEFAULT_MODEL_VERSION


def test_loading_the_service_never_calls_fit_on_the_estimator(monkeypatch):
    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("loading the inference service must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)
    service = load_inference_service()
    assert isinstance(service.model, RandomForestClassifier)


def test_predicting_never_calls_fit_on_the_estimator(service, valid_request, monkeypatch):
    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("predict() must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)
    service.predict(valid_request)  # must not raise


def test_predicting_repeatedly_never_mutates_the_model(service, valid_request):
    model = service.model
    n_estimators_before = len(model.estimators_)
    first_tree_node_count_before = model.estimators_[0].tree_.node_count

    for _ in range(5):
        service.predict(valid_request)

    assert len(model.estimators_) == n_estimators_before
    assert model.estimators_[0].tree_.node_count == first_tree_node_count_before


def test_service_module_never_imports_a_training_or_selection_function():
    import backend.app.services.inference as service_module

    forbidden = (
        "train_baseline",
        "train_random_forest",
        "train_gradient_boosting",
        "select_best_candidate",
        "refit_winner_on_train_and_val",
        "build_random_forest",
        "build_baseline_pipeline",
        "build_gradient_boosting",
    )
    for name in forbidden:
        assert not hasattr(service_module, name), (
            f"backend.app.services.inference must never bind {name!r} -- "
            "it only loads an already-frozen, already-persisted model"
        )


# --------------------------------------------------------------------------
# 16. No dataset/test-set access during inference.
# --------------------------------------------------------------------------


def test_service_module_never_imports_a_dataset_loading_function():
    import backend.app.services.inference as service_module

    forbidden = ("load_medium_dataset", "load_ml_dataset", "build_ml_dataset")
    for name in forbidden:
        assert not hasattr(service_module, name), (
            f"backend.app.services.inference must never bind {name!r} -- "
            "inference never loads or resplits a dataset"
        )


def test_loading_the_service_never_calls_the_dataset_loader(monkeypatch):
    import ml.stentguard_ml.features.loader as loader_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("loading the inference service must never read a dataset split")

    monkeypatch.setattr(loader_module, "load_medium_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "load_ml_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "build_ml_dataset", _forbidden)

    load_inference_service()  # must not raise


def test_predicting_never_calls_the_dataset_loader(service, valid_request, monkeypatch):
    import ml.stentguard_ml.features.loader as loader_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("predict() must never read a dataset split")

    monkeypatch.setattr(loader_module, "load_medium_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "load_ml_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "build_ml_dataset", _forbidden)

    service.predict(valid_request)  # must not raise


def test_predicting_does_not_modify_persisted_dataset_artifacts(service, valid_request):
    import hashlib

    from ml.stentguard_ml.features.loader import DEFAULT_FEATURES_PARQUET, DEFAULT_METADATA_JSON

    def sha256_of(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    before_features = sha256_of(DEFAULT_FEATURES_PARQUET)
    before_metadata = sha256_of(DEFAULT_METADATA_JSON)

    service.predict(valid_request)

    assert sha256_of(DEFAULT_FEATURES_PARQUET) == before_features
    assert sha256_of(DEFAULT_METADATA_JSON) == before_metadata


# --------------------------------------------------------------------------
# Singleton / dependency-injection pattern.
# --------------------------------------------------------------------------


def test_get_inference_service_returns_the_same_object_on_repeated_calls():
    first = get_inference_service()
    second = get_inference_service()
    assert first is second


def test_get_inference_service_loads_the_model_exactly_once(monkeypatch):
    import backend.app.services.inference as service_module

    calls = []
    real_load = service_module.load_inference_service

    def _spy(*args, **kwargs):
        calls.append(1)
        return real_load(*args, **kwargs)

    monkeypatch.setattr(service_module, "load_inference_service", _spy)
    get_inference_service()
    get_inference_service()
    get_inference_service()
    assert len(calls) == 1


def test_reset_inference_service_cache_forces_a_fresh_load(monkeypatch):
    import backend.app.services.inference as service_module

    calls = []
    real_load = service_module.load_inference_service

    def _spy(*args, **kwargs):
        calls.append(1)
        return real_load(*args, **kwargs)

    monkeypatch.setattr(service_module, "load_inference_service", _spy)
    get_inference_service()
    reset_inference_service_cache()
    get_inference_service()
    assert len(calls) == 2


# --------------------------------------------------------------------------
# Feature schema agreement between the service and the persisted model.
# --------------------------------------------------------------------------


def test_service_model_feature_count_matches_the_canonical_schema(service):
    assert service.model.n_features_in_ == len(MODEL_FEATURE_COLUMNS) == 17


def test_service_manifest_feature_names_match_the_canonical_schema(service):
    assert service.manifest.feature_names == MODEL_FEATURE_COLUMNS
