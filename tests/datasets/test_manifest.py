"""Tests for datasets/stentguard_datasets/manifest.py."""
from datasets.stentguard_datasets.manifest import (
    SIM_ENGINE_VERSION,
    build_run_metadata,
    compute_case_id,
    compute_run_id,
)
from datasets.stentguard_datasets.sampling import sample_standalone_run, sample_stent_pair
from datasets.stentguard_datasets.schema import METADATA_COLUMNS
from simulation.stentguard_sim.results import MODEL_VERSION

BASE_PARAMS = {
    "stenosis_percentage": 55.0,
    "heart_rate_bpm": 75.0,
    "mean_flow_ml_s": 2.0,
    "waveform_amplitude": 0.4,
    "baseline_radius_mm": 2.0,
    "vessel_length_mm": 40.0,
    "stenosis_length_mm": 6.0,
    "duration_s": 10.0,
    "timestep_s": 0.01,
    "reference_pressure_mmhg": 60.0,
    "blood_viscosity_pa_s": 3.5e-3,
}


def test_same_inputs_produce_identical_run_id():
    a = compute_run_id(seed=1, sampling_index=2, resolved_parameters=BASE_PARAMS)
    b = compute_run_id(seed=1, sampling_index=2, resolved_parameters=dict(BASE_PARAMS))
    assert a == b


def test_changing_seed_changes_run_id():
    a = compute_run_id(seed=1, sampling_index=2, resolved_parameters=BASE_PARAMS)
    b = compute_run_id(seed=2, sampling_index=2, resolved_parameters=BASE_PARAMS)
    assert a != b


def test_changing_sampling_index_changes_run_id():
    a = compute_run_id(seed=1, sampling_index=2, resolved_parameters=BASE_PARAMS)
    b = compute_run_id(seed=1, sampling_index=3, resolved_parameters=BASE_PARAMS)
    assert a != b


def test_changing_resolved_parameters_changes_run_id():
    changed = dict(BASE_PARAMS, stenosis_percentage=56.0)
    a = compute_run_id(seed=1, sampling_index=2, resolved_parameters=BASE_PARAMS)
    b = compute_run_id(seed=1, sampling_index=2, resolved_parameters=changed)
    assert a != b


def test_run_id_key_order_does_not_matter():
    reordered = dict(reversed(list(BASE_PARAMS.items())))
    a = compute_run_id(seed=1, sampling_index=2, resolved_parameters=BASE_PARAMS)
    b = compute_run_id(seed=1, sampling_index=2, resolved_parameters=reordered)
    assert a == b


def test_ids_are_opaque_and_do_not_contain_severity_names():
    severity_names = ("healthy", "mild", "moderate", "severe")
    for sampling_index in range(20):
        spec = sample_standalone_run(seed=31, sampling_index=sampling_index)
        run_id = compute_run_id(
            seed=31, sampling_index=sampling_index, resolved_parameters=spec.as_scenario_kwargs()
        )
        assert len(run_id) == 16
        assert all(c in "0123456789abcdef" for c in run_id)
        for name in severity_names:
            assert name not in run_id


def test_standalone_case_id_is_deterministic():
    run_id = compute_run_id(seed=1, sampling_index=2, resolved_parameters=BASE_PARAMS)
    a = compute_case_id(run_id)
    b = compute_case_id(run_id)
    assert a == b


def test_pre_post_pair_shares_the_same_case_id():
    pair = sample_stent_pair(seed=41, sampling_index=5)
    pre_run_id = compute_run_id(
        seed=41, sampling_index=5, resolved_parameters=pair.pre.as_scenario_kwargs()
    )
    post_run_id = compute_run_id(
        seed=41, sampling_index=5, resolved_parameters=pair.post_as_scenario_kwargs()
    )
    assert pre_run_id != post_run_id

    pre_case_id = compute_case_id(pre_run_id)
    post_case_id = compute_case_id(pre_run_id)
    assert pre_case_id == post_case_id


def test_different_anchor_run_ids_yield_different_case_ids():
    a = compute_case_id("aaaaaaaaaaaaaaaa")
    b = compute_case_id("bbbbbbbbbbbbbbbb")
    assert a != b


def test_metadata_contains_required_fields():
    record = build_run_metadata(
        run_id="deadbeefdeadbeef",
        case_id="cafebabecafebabe",
        stent_state="standalone",
        stenosis_percentage=55.0,
        severity_class="moderate",
        pre_stent_stenosis_percentage=None,
        stent_effectiveness=None,
        resistance_total_pa_s_m3=None,
        effective_radius_m=None,
        effective_area_m2=None,
        heart_rate_bpm=75.0,
        mean_flow_ml_s=2.0,
        baseline_radius_mm=2.0,
        waveform_amplitude=0.4,
        vessel_length_mm=40.0,
        stenosis_length_mm=6.0,
        blood_viscosity_pa_s=3.5e-3,
        reference_pressure_mmhg=60.0,
        seed=1,
        sampling_index=0,
    )
    assert set(record) == set(METADATA_COLUMNS)


def test_generated_at_does_not_alter_run_id():
    run_id = compute_run_id(seed=1, sampling_index=2, resolved_parameters=BASE_PARAMS)

    record_a = build_run_metadata(
        run_id=run_id,
        case_id=compute_case_id(run_id),
        stent_state="standalone",
        stenosis_percentage=55.0,
        severity_class="moderate",
        pre_stent_stenosis_percentage=None,
        stent_effectiveness=None,
        resistance_total_pa_s_m3=None,
        effective_radius_m=None,
        effective_area_m2=None,
        heart_rate_bpm=75.0,
        mean_flow_ml_s=2.0,
        baseline_radius_mm=2.0,
        waveform_amplitude=0.4,
        vessel_length_mm=40.0,
        stenosis_length_mm=6.0,
        blood_viscosity_pa_s=3.5e-3,
        reference_pressure_mmhg=60.0,
        seed=1,
        sampling_index=2,
        generated_at="2026-01-01T00:00:00+00:00",
    )
    record_b = dict(record_a, generated_at="2099-12-31T23:59:59+00:00")

    assert record_a["run_id"] == record_b["run_id"] == run_id
    recomputed = compute_run_id(seed=1, sampling_index=2, resolved_parameters=BASE_PARAMS)
    assert recomputed == run_id


def test_model_version_is_taken_from_phase2_implementation():
    assert SIM_ENGINE_VERSION == MODEL_VERSION
