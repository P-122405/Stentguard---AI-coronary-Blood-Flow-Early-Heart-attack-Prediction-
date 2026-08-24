"""Tests for datasets/stentguard_datasets/sampling.py."""
import random

import pytest

from datasets.stentguard_datasets.sampling import (
    DEFAULT_SAMPLING_RANGES,
    FIXED_BLOOD_VISCOSITY_PA_S,
    FIXED_DURATION_S,
    FIXED_REFERENCE_PRESSURE_MMHG,
    FIXED_STENOSIS_LENGTH_MM,
    FIXED_TIMESTEP_S,
    FIXED_VESSEL_LENGTH_MM,
    STENT_ELIGIBLE_SEVERITY_CLASSES,
    sample_stent_pair,
    sample_standalone_run,
)
from simulation.stentguard_sim.parameters import ScenarioParams
from simulation.stentguard_sim.scenarios import SEVERITY_CLASSES, classify_severity

ALL_SEVERITY_CLASSES = tuple(SEVERITY_CLASSES.keys())


@pytest.mark.parametrize("sampling_index", range(50))
def test_sampled_stenosis_falls_inside_selected_class(sampling_index):
    spec = sample_standalone_run(seed=1, sampling_index=sampling_index)
    low, high = SEVERITY_CLASSES[spec.severity_class]
    assert low <= spec.stenosis_percentage <= high


def test_all_four_classes_can_be_sampled():
    observed = {
        sample_standalone_run(seed=7, sampling_index=i).severity_class for i in range(200)
    }
    assert observed == set(ALL_SEVERITY_CLASSES)


@pytest.mark.parametrize("sampling_index", range(30))
def test_classify_severity_is_the_source_of_truth(sampling_index):
    spec = sample_standalone_run(seed=3, sampling_index=sampling_index)
    assert classify_severity(spec.stenosis_percentage) == spec.severity_class


@pytest.mark.parametrize("sampling_index", range(50))
def test_secondary_parameters_remain_inside_configured_ranges(sampling_index):
    spec = sample_standalone_run(seed=5, sampling_index=sampling_index)
    ranges = DEFAULT_SAMPLING_RANGES
    lo, hi = ranges.heart_rate_bpm
    assert lo <= spec.heart_rate_bpm <= hi
    lo, hi = ranges.mean_flow_ml_s
    assert lo <= spec.mean_flow_ml_s <= hi
    lo, hi = ranges.waveform_amplitude
    assert lo <= spec.waveform_amplitude <= hi
    lo, hi = ranges.baseline_radius_mm
    assert lo <= spec.baseline_radius_mm <= hi


def test_fixed_parameters_remain_fixed():
    for sampling_index in range(20):
        spec = sample_standalone_run(seed=11, sampling_index=sampling_index)
        assert spec.vessel_length_mm == FIXED_VESSEL_LENGTH_MM
        assert spec.stenosis_length_mm == FIXED_STENOSIS_LENGTH_MM
        assert spec.duration_s == FIXED_DURATION_S
        assert spec.timestep_s == FIXED_TIMESTEP_S
        assert spec.blood_viscosity_pa_s == FIXED_BLOOD_VISCOSITY_PA_S
        assert spec.reference_pressure_mmhg == FIXED_REFERENCE_PRESSURE_MMHG


def test_reference_pressure_matches_actual_phase2_default():
    default = ScenarioParams.__dataclass_fields__["reference_pressure_mmhg"].default
    assert FIXED_REFERENCE_PRESSURE_MMHG == default


def test_same_seed_produces_identical_samples():
    a = sample_standalone_run(seed=42, sampling_index=3)
    b = sample_standalone_run(seed=42, sampling_index=3)
    assert a == b


def test_different_seeds_can_produce_different_samples():
    samples_seed_1 = [sample_standalone_run(seed=1, sampling_index=i) for i in range(10)]
    samples_seed_2 = [sample_standalone_run(seed=2, sampling_index=i) for i in range(10)]
    assert samples_seed_1 != samples_seed_2


def test_sampling_index_changes_sample_identity():
    a = sample_standalone_run(seed=9, sampling_index=0)
    b = sample_standalone_run(seed=9, sampling_index=1)
    assert a != b


def test_no_unseeded_global_rng_state_is_consumed():
    global_state_before = random.getstate()
    sample_standalone_run(seed=100, sampling_index=0)
    sample_stent_pair(seed=100, sampling_index=0)
    assert random.getstate() == global_state_before


@pytest.mark.parametrize("sampling_index", range(30))
def test_stent_effectiveness_within_configured_range(sampling_index):
    pair = sample_stent_pair(seed=13, sampling_index=sampling_index)
    lo, hi = DEFAULT_SAMPLING_RANGES.stent_effectiveness
    assert lo <= pair.stent_effectiveness <= hi


@pytest.mark.parametrize("sampling_index", range(60))
def test_stent_pairing_only_allows_moderate_or_severe_pre_stent(sampling_index):
    pair = sample_stent_pair(seed=17, sampling_index=sampling_index)
    assert pair.pre.severity_class in STENT_ELIGIBLE_SEVERITY_CLASSES
    assert pair.pre.severity_class in {"moderate", "severe"}
    assert pair.pre.severity_class not in {"healthy", "mild"}


def test_stent_pair_post_stenosis_uses_real_apply_stent():
    from simulation.stentguard_sim.physics.stent import apply_stent

    pair = sample_stent_pair(seed=21, sampling_index=4)
    expected = apply_stent(pair.pre.stenosis_percentage, pair.stent_effectiveness)
    assert pair.post_stenosis_percentage == expected


def test_resolved_run_spec_kwargs_construct_a_valid_scenario_params():
    spec = sample_standalone_run(seed=23, sampling_index=1)
    scenario = ScenarioParams(name="test", **spec.as_scenario_kwargs())
    assert scenario.stenosis_percentage == spec.stenosis_percentage


def test_stent_pair_post_kwargs_construct_a_valid_scenario_params():
    pair = sample_stent_pair(seed=29, sampling_index=2)
    scenario = ScenarioParams(name="post", **pair.post_as_scenario_kwargs())
    assert scenario.stenosis_percentage == pair.post_stenosis_percentage
