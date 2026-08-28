"""Tests for backend/app/schemas/inference.py (Phase 5 Step 1: the
ML inference request/response contract).

Pure validation-logic tests -- no model is loaded here (see
test_inference_service.py for that). Uses controlled synthetic feature
payloads derived from the approved MODEL_FEATURE_COLUMNS schema, never
the real persisted dataset/test split.
"""
from __future__ import annotations

import math

import pytest

from backend.app.schemas.inference import (
    CANONICAL_CLASS_LABELS,
    InferenceRequest,
    InferenceRequestError,
    InferenceResponse,
    validate_inference_request,
)
from datasets.stentguard_datasets.schema import LEAKAGE_COLUMNS
from ml.stentguard_ml.features.loader import BOOKKEEPING_COLUMNS, MODEL_FEATURE_COLUMNS


def _valid_payload() -> dict[str, float]:
    """A controlled synthetic 17-feature payload -- plausible
    magnitudes, never sourced from the real persisted dataset."""
    return {
        "flow_mean": 3.5,
        "flow_std": 0.8,
        "flow_pulsatility_index": 0.6,
        "pressure_mean": 90.0,
        "pressure_std": 12.0,
        "pressure_pulsatility_index": 0.4,
        "pressure_drop_total_mean": 8.0,
        "pressure_drop_total_std": 1.5,
        "pressure_drop_total_max": 11.0,
        "velocity_baseline_mean": 0.3,
        "velocity_stenosis_mean": 0.9,
        "velocity_stenosis_max": 1.4,
        "velocity_stenosis_std": 0.2,
        "heart_rate_bpm": 72.0,
        "baseline_radius_mm": 2.0,
        "mean_flow_ml_s": 2.0,
        "waveform_amplitude": 0.5,
    }


# --------------------------------------------------------------------------
# Schema self-consistency.
# --------------------------------------------------------------------------


def test_valid_payload_covers_exactly_the_canonical_17_features():
    assert set(_valid_payload()) == set(MODEL_FEATURE_COLUMNS)
    assert len(_valid_payload()) == 17


# --------------------------------------------------------------------------
# 1/3. Valid request succeeds; all 17 features accepted.
# --------------------------------------------------------------------------


def test_valid_payload_is_accepted():
    request = validate_inference_request(_valid_payload())
    assert isinstance(request, InferenceRequest)
    assert len(request.features) == 17


def test_accepted_request_values_match_payload_by_name():
    payload = _valid_payload()
    request = validate_inference_request(payload)
    for name, value in zip(MODEL_FEATURE_COLUMNS, request.features):
        assert value == pytest.approx(payload[name])


def test_integer_values_are_accepted_and_coerced_to_float():
    payload = _valid_payload()
    payload["heart_rate_bpm"] = 72  # int, not float
    request = validate_inference_request(payload)
    index = MODEL_FEATURE_COLUMNS.index("heart_rate_bpm")
    assert request.features[index] == 72.0
    assert isinstance(request.features[index], float)


# --------------------------------------------------------------------------
# 4/9. Missing feature / wrong feature count (too few).
# --------------------------------------------------------------------------


def test_missing_single_feature_is_rejected():
    payload = _valid_payload()
    del payload["heart_rate_bpm"]
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "missing_features"
    assert "heart_rate_bpm" in str(exc_info.value)


def test_empty_payload_is_rejected_as_missing_features():
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request({})
    assert exc_info.value.code == "missing_features"


def test_wrong_feature_count_too_few_sets_missing_features_code():
    payload = _valid_payload()
    del payload["heart_rate_bpm"]
    del payload["waveform_amplitude"]
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "missing_features"


# --------------------------------------------------------------------------
# 5/9. Unknown feature / wrong feature count (too many).
# --------------------------------------------------------------------------


def test_unknown_extra_feature_is_rejected():
    payload = _valid_payload()
    payload["totally_made_up_feature"] = 1.0
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "unknown_features"
    assert "totally_made_up_feature" in str(exc_info.value)


def test_wrong_feature_count_too_many_is_rejected():
    payload = _valid_payload()
    payload["extra_one"] = 1.0
    payload["extra_two"] = 2.0
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "unknown_features"


# --------------------------------------------------------------------------
# 10/11. Leakage / bookkeeping columns cannot enter the model.
# --------------------------------------------------------------------------


def test_leakage_column_is_rejected_specifically():
    assert LEAKAGE_COLUMNS, "LEAKAGE_COLUMNS must not be empty for this test to be meaningful"
    payload = _valid_payload()
    payload[LEAKAGE_COLUMNS[0]] = 42.0
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "leakage_feature"
    assert LEAKAGE_COLUMNS[0] in str(exc_info.value)


def test_all_leakage_columns_are_individually_rejected():
    for column in LEAKAGE_COLUMNS:
        payload = _valid_payload()
        payload[column] = 1.0
        with pytest.raises(InferenceRequestError) as exc_info:
            validate_inference_request(payload)
        assert exc_info.value.code == "leakage_feature"


def test_bookkeeping_column_is_rejected_specifically():
    assert BOOKKEEPING_COLUMNS, "BOOKKEEPING_COLUMNS must not be empty for this test to be meaningful"
    payload = _valid_payload()
    payload[BOOKKEEPING_COLUMNS[0]] = "run-abc-123"
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "bookkeeping_feature"


def test_all_bookkeeping_columns_are_individually_rejected():
    for column in BOOKKEEPING_COLUMNS:
        payload = _valid_payload()
        payload[column] = "some-value"
        with pytest.raises(InferenceRequestError) as exc_info:
            validate_inference_request(payload)
        assert exc_info.value.code == "bookkeeping_feature"


def test_leakage_and_bookkeeping_columns_never_appear_in_a_valid_request():
    request = validate_inference_request(_valid_payload())
    # InferenceRequest only ever holds a fixed-length positional tuple
    # in MODEL_FEATURE_COLUMNS order -- there is no field name a
    # leakage/bookkeeping column could occupy even if validation were
    # bypassed upstream.
    assert len(request.features) == len(MODEL_FEATURE_COLUMNS)
    assert not (set(MODEL_FEATURE_COLUMNS) & set(LEAKAGE_COLUMNS))
    assert not (set(MODEL_FEATURE_COLUMNS) & set(BOOKKEEPING_COLUMNS))


# --------------------------------------------------------------------------
# 6. Malformed / non-numeric values.
# --------------------------------------------------------------------------


def test_string_value_is_rejected():
    payload = _valid_payload()
    payload["heart_rate_bpm"] = "seventy-two"
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "non_numeric_feature"


def test_none_value_is_rejected():
    payload = _valid_payload()
    payload["heart_rate_bpm"] = None
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "non_numeric_feature"


def test_boolean_value_is_rejected_despite_bool_being_an_int_subclass():
    payload = _valid_payload()
    payload["heart_rate_bpm"] = True
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "non_numeric_feature"


def test_list_value_is_rejected():
    payload = _valid_payload()
    payload["heart_rate_bpm"] = [72.0]
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "non_numeric_feature"


# --------------------------------------------------------------------------
# 7. NaN rejected.
# --------------------------------------------------------------------------


def test_nan_value_is_rejected():
    payload = _valid_payload()
    payload["pressure_mean"] = float("nan")
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "nan_feature"


# --------------------------------------------------------------------------
# 8. Infinity rejected.
# --------------------------------------------------------------------------


def test_positive_infinity_is_rejected():
    payload = _valid_payload()
    payload["pressure_mean"] = math.inf
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "infinite_feature"


def test_negative_infinity_is_rejected():
    payload = _valid_payload()
    payload["pressure_mean"] = -math.inf
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request(payload)
    assert exc_info.value.code == "infinite_feature"


# --------------------------------------------------------------------------
# Payload shape.
# --------------------------------------------------------------------------


def test_non_mapping_payload_is_rejected():
    with pytest.raises(InferenceRequestError) as exc_info:
        validate_inference_request([1.0] * 17)  # type: ignore[arg-type]
    assert exc_info.value.code == "invalid_payload"


# --------------------------------------------------------------------------
# 12. Canonical feature ordering is preserved regardless of input order.
# --------------------------------------------------------------------------


def test_canonical_ordering_is_preserved_regardless_of_dict_key_order():
    payload = _valid_payload()
    shuffled = dict(reversed(list(payload.items())))
    assert list(shuffled) != list(payload)  # sanity: genuinely reordered

    request_from_original = validate_inference_request(payload)
    request_from_shuffled = validate_inference_request(shuffled)

    assert request_from_original.features == request_from_shuffled.features
    for name, value in zip(MODEL_FEATURE_COLUMNS, request_from_shuffled.features):
        assert value == pytest.approx(payload[name])


def test_inference_request_rejects_wrong_length_features_tuple_directly():
    with pytest.raises(ValueError, match="17"):
        InferenceRequest(features=(1.0, 2.0, 3.0))


def test_as_ordered_row_is_a_single_row_matrix():
    request = validate_inference_request(_valid_payload())
    row = request.as_ordered_row()
    assert len(row) == 1
    assert len(row[0]) == 17


# --------------------------------------------------------------------------
# 18. Error contract is HTTP-mappable (full HTTP-status testing needs
# fastapi/httpx TestClient -- not installed in this environment; see
# the Step 1 report). This proves the exception contract itself is
# ready for that mapping.
# --------------------------------------------------------------------------


def test_inference_request_error_is_a_value_error_with_a_stable_code():
    with pytest.raises(ValueError):
        validate_inference_request({})
    try:
        validate_inference_request({})
    except InferenceRequestError as exc:
        assert isinstance(exc.code, str)
        assert exc.code  # non-empty


def test_every_validation_failure_mode_carries_a_distinct_code():
    codes: set[str] = set()

    cases = [
        {},
        {**_valid_payload(), "made_up": 1.0},
        {**_valid_payload(), LEAKAGE_COLUMNS[0]: 1.0},
        {**_valid_payload(), BOOKKEEPING_COLUMNS[0]: "x"},
        {**_valid_payload(), "heart_rate_bpm": "x"},
        {**_valid_payload(), "heart_rate_bpm": float("nan")},
        {**_valid_payload(), "heart_rate_bpm": math.inf},
    ]
    for payload in cases:
        with pytest.raises(InferenceRequestError) as exc_info:
            validate_inference_request(payload)
        codes.add(exc_info.value.code)

    assert codes == {
        "missing_features",
        "unknown_features",
        "leakage_feature",
        "bookkeeping_feature",
        "non_numeric_feature",
        "nan_feature",
        "infinite_feature",
    }


# --------------------------------------------------------------------------
# 19. Confidence terminology never describes a diagnostic probability.
# --------------------------------------------------------------------------


def test_response_terminology_does_not_claim_diagnostic_meaning():
    import inspect

    import backend.app.schemas.inference as module

    source = inspect.getsource(module)
    # Collapse whitespace/newlines so a phrase that happens to line-wrap
    # in the docstring still matches as a contiguous phrase.
    lowered = " ".join(source.lower().split())

    # Phrases that would only appear if confidence/the prediction were
    # (wrongly) presented as diagnostic -- not the required disclaimer
    # itself, which legitimately contains "diagnostic probability" and
    # "medical diagnosis" inside a negation ("never a...").
    forbidden_phrases = (
        "probability of disease",
        "is a diagnostic probability",
        "represents a diagnostic probability",
        "this is a medical diagnosis",
        "diagnoses disease",
    )
    for phrase in forbidden_phrases:
        assert phrase not in lowered, f"forbidden phrase found in schema source: {phrase!r}"

    # The module must carry the explicit non-diagnostic caveat somewhere.
    assert "never a diagnostic probability" in lowered or "not a diagnostic probability" in lowered


def test_response_uses_confidence_and_flow_state_field_names():
    # Matches Section 24's own ml_prediction payload shape exactly:
    # {"flow_state": "moderate", "confidence": 0.82}.
    response = InferenceResponse(flow_state="moderate", confidence=0.82, model_version="random_forest_v1")
    assert response.flow_state in CANONICAL_CLASS_LABELS
    assert 0.0 <= response.confidence <= 1.0
