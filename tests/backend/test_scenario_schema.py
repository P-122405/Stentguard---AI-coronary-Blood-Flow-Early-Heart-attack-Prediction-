"""Tests for backend/app/schemas/scenario.py (Phase 5 Step 6A: the
Section 12 scenario configuration schema).

Pure schema/validation tests -- no file I/O, no registry, no FastAPI
app involved.
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from backend.app.schemas.scenario import (
    ScenarioConfig,
    ScenarioListResponse,
    ScenarioSummary,
    StenosisConfig,
    StentConfig,
    VesselConfig,
)


def _valid_scenario_dict(**overrides) -> dict:
    base = {
        "id": "test-scenario",
        "label": "Test Scenario",
        "vessel": {"radius_mm": 2.0, "length_mm": 40.0},
        "stenosis": {"severity_pct": 55.0, "length_mm": 6.0},
        "stent": {"present": False},
        "heart_rate_bpm": 75.0,
        "duration_s": 10.0,
        "tags": ["stenosis"],
    }
    base.update(overrides)
    return base


# --------------------------------------------------------------------------
# Valid configuration accepted.
# --------------------------------------------------------------------------


def test_valid_scenario_is_accepted():
    config = ScenarioConfig.model_validate(_valid_scenario_dict())
    assert config.id == "test-scenario"
    assert config.vessel.radius_mm == 2.0
    assert config.stenosis.severity_pct == 55.0
    assert config.stent.present is False


def test_valid_stented_scenario_is_accepted():
    payload = _valid_scenario_dict(stent={"present": True, "effectiveness": 0.85})
    config = ScenarioConfig.model_validate(payload)
    assert config.stent.present is True
    assert config.stent.effectiveness == 0.85


def test_tags_default_to_empty_list_when_omitted():
    payload = _valid_scenario_dict()
    del payload["tags"]
    config = ScenarioConfig.model_validate(payload)
    assert config.tags == []


# --------------------------------------------------------------------------
# Missing required fields.
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "missing_field", ["id", "label", "vessel", "stenosis", "stent", "heart_rate_bpm", "duration_s"]
)
def test_missing_required_field_is_rejected(missing_field):
    payload = _valid_scenario_dict()
    del payload[missing_field]
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_missing_vessel_radius_mm_is_rejected():
    payload = _valid_scenario_dict(vessel={"length_mm": 40.0})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_missing_stenosis_severity_pct_is_rejected():
    payload = _valid_scenario_dict(stenosis={"length_mm": 6.0})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_missing_stent_present_is_rejected():
    payload = _valid_scenario_dict(stent={"effectiveness": 0.5})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


# --------------------------------------------------------------------------
# Unknown/extra fields rejected (Section 12: "fails fast and visibly").
# --------------------------------------------------------------------------


def test_unknown_top_level_field_is_rejected():
    payload = _valid_scenario_dict(unexpected_field="surprise")
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_unknown_vessel_field_is_rejected():
    payload = _valid_scenario_dict(vessel={"radius_mm": 2.0, "length_mm": 40.0, "material": "steel"})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_original_architecture_location_frac_field_is_rejected():
    # location_frac was never implemented anywhere in the physics model
    # (see backend/app/schemas/scenario.py's module docstring) -- a
    # scenario file that still uses it must fail loudly, not be
    # silently accepted/ignored.
    payload = _valid_scenario_dict(
        stenosis={"severity_pct": 55.0, "length_mm": 6.0, "location_frac": 0.5}
    )
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_original_architecture_recovery_compliance_factor_fields_are_rejected():
    payload = _valid_scenario_dict(
        stent={"present": True, "recovery_factor": 0.95, "compliance_factor": 0.6}
    )
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


# --------------------------------------------------------------------------
# Invalid/out-of-range values.
# --------------------------------------------------------------------------


def test_negative_vessel_radius_is_rejected():
    payload = _valid_scenario_dict(vessel={"radius_mm": -1.0, "length_mm": 40.0})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_zero_vessel_length_is_rejected():
    payload = _valid_scenario_dict(vessel={"radius_mm": 2.0, "length_mm": 0.0})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_severity_pct_of_100_is_rejected():
    # Matches ScenarioParams.__post_init__'s own bound exactly: complete
    # occlusion (100%) is out of scope for the reduced-order model.
    payload = _valid_scenario_dict(stenosis={"severity_pct": 100.0, "length_mm": 6.0})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_negative_severity_pct_is_rejected():
    payload = _valid_scenario_dict(stenosis={"severity_pct": -5.0, "length_mm": 6.0})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_zero_heart_rate_is_rejected():
    payload = _valid_scenario_dict(heart_rate_bpm=0.0)
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_negative_duration_is_rejected():
    payload = _valid_scenario_dict(duration_s=-10.0)
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_stent_effectiveness_above_1_is_rejected():
    payload = _valid_scenario_dict(stent={"present": True, "effectiveness": 1.5})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_stent_effectiveness_below_0_is_rejected():
    payload = _valid_scenario_dict(stent={"present": True, "effectiveness": -0.1})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_empty_id_is_rejected():
    payload = _valid_scenario_dict(id="")
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


# --------------------------------------------------------------------------
# Cross-field validation: stent.present <-> stent.effectiveness agreement.
# --------------------------------------------------------------------------


def test_stent_present_true_without_effectiveness_is_rejected():
    payload = _valid_scenario_dict(stent={"present": True})
    with pytest.raises(ValidationError, match="effectiveness is required"):
        ScenarioConfig.model_validate(payload)


def test_stent_present_false_with_effectiveness_is_rejected():
    payload = _valid_scenario_dict(stent={"present": False, "effectiveness": 0.5})
    with pytest.raises(ValidationError, match="must be omitted"):
        ScenarioConfig.model_validate(payload)


def test_stent_config_validated_directly_accepts_present_with_effectiveness():
    stent = StentConfig(present=True, effectiveness=0.85)
    assert stent.effectiveness == 0.85


def test_stent_config_validated_directly_accepts_absent_without_effectiveness():
    stent = StentConfig(present=False)
    assert stent.effectiveness is None


# --------------------------------------------------------------------------
# Malformed types.
# --------------------------------------------------------------------------


def test_non_dict_payload_is_rejected():
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(["not", "a", "dict"])


def test_string_where_number_expected_is_rejected():
    payload = _valid_scenario_dict(heart_rate_bpm="seventy-five")
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


def test_string_where_bool_expected_is_rejected():
    payload = _valid_scenario_dict(stent={"present": "yes"})
    with pytest.raises(ValidationError):
        ScenarioConfig.model_validate(payload)


# --------------------------------------------------------------------------
# ScenarioSummary / ScenarioListResponse.
# --------------------------------------------------------------------------


def test_scenario_summary_from_config_extracts_the_right_fields():
    config = ScenarioConfig.model_validate(_valid_scenario_dict(tags=["a", "b"]))
    summary = ScenarioSummary.from_config(config)
    assert summary.id == config.id
    assert summary.label == config.label
    assert summary.tags == ["a", "b"]


def test_scenario_list_response_holds_a_list_of_summaries():
    config = ScenarioConfig.model_validate(_valid_scenario_dict())
    response = ScenarioListResponse(scenarios=[ScenarioSummary.from_config(config)])
    assert len(response.scenarios) == 1
