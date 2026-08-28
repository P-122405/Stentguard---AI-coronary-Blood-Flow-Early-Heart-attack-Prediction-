"""Tests for backend/app/services/simulation_session.py (Phase 5 Step
6B: the in-memory session store).

Uses the real Step 6A scenario registry (read-only) to obtain
ScenarioConfig objects to start sessions with -- never a fabricated
config.
"""
from __future__ import annotations

import pytest

from backend.app.schemas.simulation import SessionStatus
from backend.app.services.scenario_registry import get_scenario_registry, reset_scenario_registry_cache
from backend.app.services.simulation_session import (
    SessionNotFoundError,
    SimulationSessionStore,
    get_session_store,
    reset_session_store,
)
from simulation.stentguard_sim.results import SimulationResult


@pytest.fixture(autouse=True)
def _clear_caches():
    reset_scenario_registry_cache()
    reset_session_store()
    yield
    reset_scenario_registry_cache()
    reset_session_store()


@pytest.fixture()
def severe_scenario():
    return get_scenario_registry()["severe"]


@pytest.fixture()
def stented_scenario():
    return get_scenario_registry()["stented"]


@pytest.fixture()
def store() -> SimulationSessionStore:
    return SimulationSessionStore()


# --------------------------------------------------------------------------
# start(): session model, unique ids, real computed result.
# --------------------------------------------------------------------------


def test_start_returns_a_running_session(store, severe_scenario):
    session = store.start(severe_scenario)
    assert session.status == SessionStatus.RUNNING
    assert session.scenario_id == "severe"
    assert session.stopped_at is None


def test_start_produces_a_real_simulation_result(store, severe_scenario):
    session = store.start(severe_scenario)
    assert isinstance(session.result, SimulationResult)
    assert len(session.result.time) > 1
    assert len(session.result.flow) == len(session.result.time)


def test_start_uses_the_correct_stenosis_percentage_for_a_non_stented_scenario(store, severe_scenario):
    session = store.start(severe_scenario)
    assert session.result.scenario.stenosis_percentage == severe_scenario.stenosis.severity_pct


def test_start_applies_the_real_stent_transform_for_a_stented_scenario(store, stented_scenario):
    from simulation.stentguard_sim.physics.stent import apply_stent

    session = store.start(stented_scenario)
    expected_residual = apply_stent(
        stented_scenario.stenosis.severity_pct, stented_scenario.stent.effectiveness
    )
    assert session.result.scenario.stenosis_percentage == pytest.approx(expected_residual)
    assert session.result.scenario.stenosis_percentage < stented_scenario.stenosis.severity_pct


def test_start_uses_scenario_geometry_and_timing_fields(store, severe_scenario):
    session = store.start(severe_scenario)
    scenario_params = session.result.scenario
    assert scenario_params.baseline_radius_mm == severe_scenario.vessel.radius_mm
    assert scenario_params.vessel_length_mm == severe_scenario.vessel.length_mm
    assert scenario_params.stenosis_length_mm == severe_scenario.stenosis.length_mm
    assert scenario_params.heart_rate_bpm == severe_scenario.heart_rate_bpm
    assert scenario_params.duration_s == severe_scenario.duration_s


def test_repeated_starts_produce_unique_session_ids(store, severe_scenario):
    a = store.start(severe_scenario)
    b = store.start(severe_scenario)
    assert a.session_id != b.session_id


def test_repeated_starts_of_the_same_scenario_produce_identical_trajectories(store, severe_scenario):
    # The engine is purely deterministic -- two sessions for the same
    # scenario must compute bit-identical results.
    a = store.start(severe_scenario)
    b = store.start(severe_scenario)
    assert a.result.flow == b.result.flow
    assert a.result.pressure == b.result.pressure


def test_start_never_mutates_the_scenario_config(store, severe_scenario):
    import copy

    before = copy.deepcopy(severe_scenario)
    store.start(severe_scenario)
    assert severe_scenario == before


# --------------------------------------------------------------------------
# get(): lookup, not-found.
# --------------------------------------------------------------------------


def test_get_returns_the_started_session(store, severe_scenario):
    session = store.start(severe_scenario)
    fetched = store.get(session.session_id)
    assert fetched is session


def test_get_raises_session_not_found_for_unknown_id(store):
    with pytest.raises(SessionNotFoundError):
        store.get("does-not-exist")


# --------------------------------------------------------------------------
# stop(): lifecycle, idempotency, not-found.
# --------------------------------------------------------------------------


def test_stop_transitions_a_running_session_to_stopped(store, severe_scenario):
    session = store.start(severe_scenario)
    stopped = store.stop(session.session_id)
    assert stopped.status == SessionStatus.STOPPED
    assert stopped.stopped_at is not None


def test_stop_is_idempotent_on_an_already_stopped_session(store, severe_scenario):
    session = store.start(severe_scenario)
    first_stop = store.stop(session.session_id)
    second_stop = store.stop(session.session_id)
    assert second_stop.status == SessionStatus.STOPPED
    assert second_stop.stopped_at == first_stop.stopped_at  # not re-timestamped


def test_stop_raises_session_not_found_for_unknown_id(store):
    with pytest.raises(SessionNotFoundError):
        store.stop("does-not-exist")


def test_stop_does_not_discard_the_computed_result(store, severe_scenario):
    session = store.start(severe_scenario)
    stopped = store.stop(session.session_id)
    assert stopped.result is session.result


# --------------------------------------------------------------------------
# Session isolation: stopping one session never affects another.
# --------------------------------------------------------------------------


def test_stopping_one_session_does_not_affect_another(store, severe_scenario, stented_scenario):
    a = store.start(severe_scenario)
    b = store.start(stented_scenario)
    store.stop(a.session_id)
    assert store.get(a.session_id).status == SessionStatus.STOPPED
    assert store.get(b.session_id).status == SessionStatus.RUNNING


# --------------------------------------------------------------------------
# clear(): test-only reset.
# --------------------------------------------------------------------------


def test_clear_removes_all_sessions(store, severe_scenario):
    session = store.start(severe_scenario)
    store.clear()
    with pytest.raises(SessionNotFoundError):
        store.get(session.session_id)


# --------------------------------------------------------------------------
# Never trains/refits/selects a model, never regenerates a dataset.
# --------------------------------------------------------------------------


def test_starting_a_session_never_calls_fit(store, severe_scenario, monkeypatch):
    from sklearn.ensemble import RandomForestClassifier

    def _forbidden_fit(self, *args, **kwargs):
        raise AssertionError("starting a simulation session must never call .fit()")

    monkeypatch.setattr(RandomForestClassifier, "fit", _forbidden_fit)
    store.start(severe_scenario)  # must not raise


def test_starting_a_session_never_calls_the_dataset_loader(store, severe_scenario, monkeypatch):
    import ml.stentguard_ml.features.loader as loader_module

    def _forbidden(*args, **kwargs):
        raise AssertionError("starting a simulation session must never read a dataset split")

    monkeypatch.setattr(loader_module, "load_medium_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "load_ml_dataset", _forbidden)
    monkeypatch.setattr(loader_module, "build_ml_dataset", _forbidden)
    store.start(severe_scenario)  # must not raise


def test_session_service_module_never_binds_a_training_or_selection_symbol():
    import backend.app.services.simulation_session as session_module

    forbidden = (
        "train_baseline",
        "train_random_forest",
        "train_gradient_boosting",
        "select_best_candidate",
        "refit_winner_on_train_and_val",
        "build_and_save_final_model",
        "generate_dataset",
        "write_dataset",
    )
    for name in forbidden:
        assert not hasattr(session_module, name)


def test_session_service_never_imports_run_simulation_directly():
    # Must go through the existing simulate/simulate_after_stent entry
    # points (which correctly apply the real stent transform), never
    # construct ScenarioParams / call run_simulation by hand.
    import backend.app.services.simulation_session as session_module

    assert not hasattr(session_module, "run_simulation")
    assert not hasattr(session_module, "ScenarioParams")


# --------------------------------------------------------------------------
# Singleton / dependency-injection pattern.
# --------------------------------------------------------------------------


def test_get_session_store_returns_the_same_object_on_repeated_calls():
    first = get_session_store()
    second = get_session_store()
    assert first is second


def test_reset_session_store_produces_a_fresh_empty_store(severe_scenario_id="severe"):
    store1 = get_session_store()
    registry = get_scenario_registry()
    session = store1.start(registry["severe"])
    reset_session_store()
    store2 = get_session_store()
    assert store2 is not store1
    with pytest.raises(SessionNotFoundError):
        store2.get(session.session_id)
