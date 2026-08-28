"""Tests for backend/app/services/scenario_registry.py (Phase 5 Step
6A: loading/validating config/scenarios/*.yaml).

Tests against the real `config/scenarios/` (read-only) plus isolated
`tmp_path` directories for malformed/duplicate-id cases -- never
writes to the real scenario files.
"""
from __future__ import annotations

import pytest
import yaml

from backend.app.schemas.scenario import ScenarioConfig
from backend.app.services.scenario_registry import (
    SCENARIOS_DIR,
    ScenarioRegistryError,
    get_scenario_registry,
    load_scenario_registry,
    reset_scenario_registry_cache,
)


@pytest.fixture(autouse=True)
def _clear_registry_cache():
    reset_scenario_registry_cache()
    yield
    reset_scenario_registry_cache()


def _valid_scenario_yaml(scenario_id: str = "sample") -> str:
    return yaml.safe_dump(
        {
            "id": scenario_id,
            "label": "Sample",
            "vessel": {"radius_mm": 2.0, "length_mm": 40.0},
            "stenosis": {"severity_pct": 55.0, "length_mm": 6.0},
            "stent": {"present": False},
            "heart_rate_bpm": 75.0,
            "duration_s": 10.0,
            "tags": ["stenosis"],
        }
    )


# --------------------------------------------------------------------------
# Real config/scenarios/ -- valid loading, discovery, deterministic order.
# --------------------------------------------------------------------------


def test_scenarios_dir_points_at_the_real_config_directory():
    assert SCENARIOS_DIR.name == "scenarios"
    assert SCENARIOS_DIR.parent.name == "config"


def test_registry_discovers_all_five_canonical_scenarios():
    registry = load_scenario_registry()
    assert set(registry) == {"healthy", "mild", "moderate", "severe", "stented"}


def test_registry_values_are_validated_scenario_config_instances():
    registry = load_scenario_registry()
    for config in registry.values():
        assert isinstance(config, ScenarioConfig)


def test_registry_discovery_is_deterministically_ordered():
    registry = load_scenario_registry()
    assert list(registry) == ["healthy", "mild", "moderate", "severe", "stented"]


def test_repeated_loads_produce_identical_results():
    first = load_scenario_registry()
    second = load_scenario_registry()
    assert first == second


def test_only_the_stented_scenario_has_stent_present():
    registry = load_scenario_registry()
    for scenario_id, config in registry.items():
        expected = scenario_id == "stented"
        assert config.stent.present == expected, scenario_id


def test_severity_pct_matches_canonical_preset_values():
    # Cross-checked against the real, already-existing project constant
    # -- not hand-typed expected values.
    from simulation.stentguard_sim.scenarios.presets import PRESET_STENOSIS_PERCENTAGE

    registry = load_scenario_registry()
    assert registry["healthy"].stenosis.severity_pct == PRESET_STENOSIS_PERCENTAGE["healthy"]
    assert registry["mild"].stenosis.severity_pct == PRESET_STENOSIS_PERCENTAGE["mild"]
    assert registry["moderate"].stenosis.severity_pct == PRESET_STENOSIS_PERCENTAGE["moderate"]
    assert registry["severe"].stenosis.severity_pct == PRESET_STENOSIS_PERCENTAGE["severe"]
    assert registry["stented"].stenosis.severity_pct == PRESET_STENOSIS_PERCENTAGE["severe"]


def test_stent_effectiveness_matches_the_project_default():
    from simulation.stentguard_sim.physics.stent import DEFAULT_STENT_EFFECTIVENESS

    registry = load_scenario_registry()
    assert registry["stented"].stent.effectiveness == DEFAULT_STENT_EFFECTIVENESS


def test_shared_geometry_fields_match_scenario_params_defaults():
    from simulation.stentguard_sim.parameters import ScenarioParams

    defaults = ScenarioParams(name="probe", stenosis_percentage=0.0)
    registry = load_scenario_registry()
    for scenario_id, config in registry.items():
        assert config.vessel.radius_mm == defaults.baseline_radius_mm, scenario_id
        assert config.vessel.length_mm == defaults.vessel_length_mm, scenario_id
        assert config.stenosis.length_mm == defaults.stenosis_length_mm, scenario_id
        assert config.heart_rate_bpm == defaults.heart_rate_bpm, scenario_id
        assert config.duration_s == defaults.duration_s, scenario_id


def test_loading_the_registry_does_not_write_to_any_scenario_file():
    import hashlib

    before = {
        path: hashlib.sha256(path.read_bytes()).hexdigest() for path in SCENARIOS_DIR.glob("*.yaml")
    }
    load_scenario_registry()
    after = {
        path: hashlib.sha256(path.read_bytes()).hexdigest() for path in SCENARIOS_DIR.glob("*.yaml")
    }
    assert before == after


def test_loading_the_registry_never_executes_a_simulation(monkeypatch):
    import simulation.stentguard_sim.scenarios.presets as presets_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("loading the scenario registry must never run a simulation")

    monkeypatch.setattr(presets_module, "simulate_scenario", _forbidden)
    monkeypatch.setattr(presets_module, "simulate", _forbidden)
    load_scenario_registry()  # must not raise


def test_registry_module_never_binds_a_simulate_function():
    import backend.app.services.scenario_registry as registry_module

    assert not hasattr(registry_module, "simulate_scenario")
    assert not hasattr(registry_module, "run_simulation")


# --------------------------------------------------------------------------
# Malformed / invalid scenario files (tmp_path -- never the real config/).
# --------------------------------------------------------------------------


def test_malformed_yaml_syntax_raises_registry_error(tmp_path):
    (tmp_path / "broken.yaml").write_text("id: [this is not: valid: yaml")
    with pytest.raises(ScenarioRegistryError, match="malformed YAML"):
        load_scenario_registry(tmp_path)


def test_yaml_that_is_not_a_mapping_raises_registry_error(tmp_path):
    (tmp_path / "list.yaml").write_text("- one\n- two\n")
    with pytest.raises(ScenarioRegistryError, match="mapping"):
        load_scenario_registry(tmp_path)


def test_schema_invalid_scenario_raises_registry_error(tmp_path):
    (tmp_path / "bad.yaml").write_text(
        yaml.safe_dump({"id": "bad", "label": "Bad", "heart_rate_bpm": 75.0})
    )
    with pytest.raises(ScenarioRegistryError, match="invalid scenario config"):
        load_scenario_registry(tmp_path)


def test_scenario_id_is_independent_of_its_filename(tmp_path):
    # id is sourced from the YAML's own `id:` field, not derived from
    # or required to match the filename (see scenario_registry.py's
    # own docstring for why).
    (tmp_path / "case_04.yaml").write_text(_valid_scenario_yaml(scenario_id="custom-id"))
    registry = load_scenario_registry(tmp_path)
    assert set(registry) == {"custom-id"}


def test_missing_scenarios_directory_raises_registry_error(tmp_path):
    missing = tmp_path / "does-not-exist"
    with pytest.raises(ScenarioRegistryError, match="not found"):
        load_scenario_registry(missing)


def test_empty_scenarios_directory_yields_empty_registry(tmp_path):
    registry = load_scenario_registry(tmp_path)
    assert registry == {}


def test_non_yaml_files_are_ignored(tmp_path):
    (tmp_path / "sample.yaml").write_text(_valid_scenario_yaml("sample"))
    (tmp_path / "README.md").write_text("not a scenario")
    registry = load_scenario_registry(tmp_path)
    assert set(registry) == {"sample"}


# --------------------------------------------------------------------------
# Duplicate scenario IDs.
# --------------------------------------------------------------------------


def test_duplicate_scenario_id_raises_registry_error(tmp_path):
    (tmp_path / "a.yaml").write_text(_valid_scenario_yaml("dup"))
    (tmp_path / "b.yaml").write_text(_valid_scenario_yaml("dup"))
    with pytest.raises(ScenarioRegistryError, match="duplicate scenario id"):
        load_scenario_registry(tmp_path)


# --------------------------------------------------------------------------
# Singleton / caching behavior (mirrors the inference service's own).
# --------------------------------------------------------------------------


def test_get_scenario_registry_returns_the_same_object_on_repeated_calls():
    first = get_scenario_registry()
    second = get_scenario_registry()
    assert first is second


def test_get_scenario_registry_loads_exactly_once(monkeypatch):
    import backend.app.services.scenario_registry as registry_module

    calls = []
    real_load = registry_module.load_scenario_registry

    def _spy(*args, **kwargs):
        calls.append(1)
        return real_load(*args, **kwargs)

    monkeypatch.setattr(registry_module, "load_scenario_registry", _spy)
    get_scenario_registry()
    get_scenario_registry()
    get_scenario_registry()
    assert len(calls) == 1


def test_reset_scenario_registry_cache_forces_a_fresh_load(monkeypatch):
    import backend.app.services.scenario_registry as registry_module

    calls = []
    real_load = registry_module.load_scenario_registry

    def _spy(*args, **kwargs):
        calls.append(1)
        return real_load(*args, **kwargs)

    monkeypatch.setattr(registry_module, "load_scenario_registry", _spy)
    get_scenario_registry()
    reset_scenario_registry_cache()
    get_scenario_registry()
    assert len(calls) == 2


def test_get_scenario_registry_respects_a_monkeypatched_scenarios_dir(tmp_path, monkeypatch):
    import backend.app.services.scenario_registry as registry_module

    (tmp_path / "only-one.yaml").write_text(_valid_scenario_yaml("only-one"))
    monkeypatch.setattr(registry_module, "SCENARIOS_DIR", tmp_path)

    registry = get_scenario_registry()
    assert set(registry) == {"only-one"}


def test_get_scenario_registry_raises_on_malformed_scenario(tmp_path, monkeypatch):
    import backend.app.services.scenario_registry as registry_module

    (tmp_path / "broken.yaml").write_text("not: [valid: yaml")
    monkeypatch.setattr(registry_module, "SCENARIOS_DIR", tmp_path)

    with pytest.raises(ScenarioRegistryError):
        get_scenario_registry()
