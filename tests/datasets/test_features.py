"""Tests for datasets/stentguard_datasets/features.py."""
import math

import pytest

from datasets.stentguard_datasets.features import (
    extract_features_from_result,
    extract_window_features,
    simulation_result_to_signal_map,
)
from datasets.stentguard_datasets.schema import FEATURE_COLUMNS, LEAKAGE_COLUMNS
from datasets.stentguard_datasets.windowing import Window
from simulation.stentguard_sim.scenarios import simulate_scenario

SQRT2 = math.sqrt(2.0)


def _make_window(**signal_overrides) -> Window:
    signals = {
        "flow_ml_s": (1.0, 2.0, 3.0, 4.0, 5.0),
        "pressure_mmhg": (10.0, 20.0, 30.0, 40.0, 50.0),
        "pressure_drop_total_mmhg": (2.0, 4.0, 6.0, 8.0, 10.0),
        "velocity_baseline_m_s": (0.1, 0.2, 0.3, 0.2, 0.1),
        "velocity_stenosis_m_s": (1.0, 3.0, 2.0, 5.0, 4.0),
    }
    signals.update(signal_overrides)
    return Window(
        window_index=7,
        start_s=1.6,
        end_s=3.2,
        time=(1.6, 1.8, 2.0, 2.2, 2.4),
        signals=signals,
        n_cycles_in_window=2.0,
    )


def _extract(window=None, **kwargs):
    window = window or _make_window()
    defaults = dict(
        run_id="run-abc123",
        heart_rate_bpm=75.0,
        baseline_radius_mm=2.0,
        mean_flow_ml_s=2.0,
        waveform_amplitude=0.4,
    )
    defaults.update(kwargs)
    return extract_window_features(window, **defaults)


def test_mean_calculation():
    record = _extract()
    assert record["flow_mean"] == pytest.approx(3.0)
    assert record["pressure_mean"] == pytest.approx(30.0)


def test_population_standard_deviation_ddof0():
    record = _extract()
    assert record["flow_std"] == pytest.approx(SQRT2)
    assert record["pressure_std"] == pytest.approx(10.0 * SQRT2)


def test_pulsatility_index_formula():
    record = _extract()
    assert record["flow_pulsatility_index"] == pytest.approx((5.0 - 1.0) / 3.0)
    assert record["pressure_pulsatility_index"] == pytest.approx((50.0 - 10.0) / 30.0)


def test_pressure_drop_mean_std_max():
    record = _extract()
    assert record["pressure_drop_total_mean"] == pytest.approx(6.0)
    assert record["pressure_drop_total_std"] == pytest.approx(2.0 * SQRT2)
    assert record["pressure_drop_total_max"] == pytest.approx(10.0)


def test_velocity_mean_max_std():
    record = _extract()
    assert record["velocity_baseline_mean"] == pytest.approx(0.18)
    assert record["velocity_stenosis_mean"] == pytest.approx(3.0)
    assert record["velocity_stenosis_max"] == pytest.approx(5.0)
    assert record["velocity_stenosis_std"] == pytest.approx(SQRT2)


def test_run_id_propagation():
    record = _extract(run_id="my-run-id")
    assert record["run_id"] == "my-run-id"


def test_window_index_propagation():
    window = _make_window()
    record = _extract(window=window)
    assert record["window_index"] == window.window_index == 7


def test_window_metadata_propagation():
    window = _make_window()
    record = _extract(window=window)
    assert record["window_start_s"] == window.start_s
    assert record["window_end_s"] == window.end_s
    assert record["n_cycles_in_window"] == window.n_cycles_in_window


def test_known_configuration_propagation():
    record = _extract(
        heart_rate_bpm=88.0, baseline_radius_mm=2.1, mean_flow_ml_s=1.9, waveform_amplitude=0.35
    )
    assert record["heart_rate_bpm"] == 88.0
    assert record["baseline_radius_mm"] == 2.1
    assert record["mean_flow_ml_s"] == 1.9
    assert record["waveform_amplitude"] == 0.35


def test_no_leakage_columns_present():
    record = _extract()
    for column in LEAKAGE_COLUMNS:
        assert column not in record


def test_feature_column_ordering_matches_schema():
    record = _extract()
    assert set(record.keys()) == set(FEATURE_COLUMNS)
    assert list(record.keys()) == list(FEATURE_COLUMNS)


def test_zero_mean_pulsatility_raises_value_error():
    window = _make_window(flow_ml_s=(-1.0, 0.0, 1.0))
    with pytest.raises(ValueError, match="zero-mean"):
        _extract(window=window)


def test_nan_input_is_rejected():
    window = _make_window(pressure_mmhg=(10.0, float("nan"), 30.0, 40.0, 50.0))
    with pytest.raises(ValueError, match="non-finite"):
        _extract(window=window)


def test_inf_input_is_rejected():
    window = _make_window(velocity_stenosis_m_s=(1.0, float("inf"), 2.0, 5.0, 4.0))
    with pytest.raises(ValueError, match="non-finite"):
        _extract(window=window)


def test_same_input_produces_identical_feature_output():
    a = _extract()
    b = _extract()
    assert a == b


def test_simulation_result_to_signal_map_uses_real_output_fields():
    result = simulate_scenario("severe")
    signal_map = simulation_result_to_signal_map(result)
    assert signal_map["flow_ml_s"] == list(result.flow)
    assert signal_map["pressure_mmhg"] == list(result.pressure)
    assert signal_map["pressure_drop_total_mmhg"] == list(result.pressure_drop.total)
    assert signal_map["velocity_baseline_m_s"] == list(result.velocity.baseline)
    assert signal_map["velocity_stenosis_m_s"] == list(result.velocity.stenosis)


def test_actual_phase2_simulation_result_produces_valid_feature_rows():
    result = simulate_scenario("moderate")
    records = extract_features_from_result(result, run_id="integration-run")
    assert len(records) > 0
    for index, record in enumerate(records):
        assert set(record.keys()) == set(FEATURE_COLUMNS)
        assert record["run_id"] == "integration-run"
        assert record["window_index"] == index
        assert record["heart_rate_bpm"] == result.scenario.heart_rate_bpm
        assert record["baseline_radius_mm"] == result.scenario.baseline_radius_mm
        assert record["mean_flow_ml_s"] == result.scenario.mean_flow_ml_s
        assert record["waveform_amplitude"] == result.scenario.waveform_amplitude
        for column in LEAKAGE_COLUMNS:
            assert column not in record


def test_feature_records_convert_directly_to_dataframe():
    pd = pytest.importorskip("pandas")
    result = simulate_scenario("mild")
    records = extract_features_from_result(result, run_id="df-run")
    df = pd.DataFrame(records, columns=FEATURE_COLUMNS)
    assert list(df.columns) == list(FEATURE_COLUMNS)
    assert len(df) == len(records)
