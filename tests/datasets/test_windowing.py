"""Tests for datasets/stentguard_datasets/windowing.py."""
import math

import pytest

from datasets.stentguard_datasets.windowing import (
    cardiac_cycle_duration_s,
    extract_windows,
    remove_warmup,
    window_time_series,
)
from simulation.stentguard_sim.scenarios import simulate_scenario

# heart_rate_bpm=60 -> cycle=1.0s, dt=0.1s (10 samples/cycle), 100 samples -> t in [0.0, 9.9].
HR = 60.0
TIME = [i / 10 for i in range(100)]
SIGNAL = {"x": [float(i) for i in range(100)]}


def _copy_inputs():
    return list(TIME), {"x": list(SIGNAL["x"])}


def test_cardiac_cycle_duration():
    assert cardiac_cycle_duration_s(60.0) == pytest.approx(1.0)
    assert cardiac_cycle_duration_s(120.0) == pytest.approx(0.5)
    assert cardiac_cycle_duration_s(75.0) == pytest.approx(0.8)


@pytest.mark.parametrize("bad_hr", [0.0, -10.0, float("nan"), float("inf")])
def test_cardiac_cycle_duration_rejects_invalid_heart_rate(bad_hr):
    with pytest.raises(ValueError):
        cardiac_cycle_duration_s(bad_hr)


def test_warmup_removal_discards_first_two_cycles():
    time, signals = _copy_inputs()
    trimmed_time, trimmed_signals = remove_warmup(time, signals, heart_rate_bpm=HR)
    assert trimmed_time[0] == pytest.approx(2.0)
    assert len(trimmed_time) == 80
    assert trimmed_signals["x"][0] == pytest.approx(20.0)


def test_complete_windows_only_no_incomplete_trailing_window():
    windows = extract_windows(*_copy_inputs(), heart_rate_bpm=HR)
    # Post warm-up: t in [2.0, 9.9], 7.9s available. window=2s, step=1s.
    # Last complete window start=7.0 end=9.0 (<=9.9); start=8.0 end=10.0 would exceed 9.9.
    assert windows[-1].end_s <= 9.9 + 1e-9
    assert len(windows) == 6


def test_expected_window_count_on_synthetic_array():
    windows = extract_windows(*_copy_inputs(), heart_rate_bpm=HR)
    assert len(windows) == 6


def test_window_start_end_times_are_deterministic():
    windows = extract_windows(*_copy_inputs(), heart_rate_bpm=HR)
    expected_starts = [2.0, 3.0, 4.0, 5.0, 6.0, 7.0]
    for window, expected_start in zip(windows, expected_starts):
        assert window.start_s == pytest.approx(expected_start)
        assert window.end_s == pytest.approx(expected_start + 2.0)


def test_step_size_is_one_cardiac_cycle():
    windows = extract_windows(*_copy_inputs(), heart_rate_bpm=HR)
    for a, b in zip(windows, windows[1:]):
        assert b.start_s - a.start_s == pytest.approx(1.0)


def test_window_duration_is_two_cardiac_cycles():
    windows = extract_windows(*_copy_inputs(), heart_rate_bpm=HR)
    for window in windows:
        assert window.end_s - window.start_s == pytest.approx(2.0)


def test_every_window_contains_enough_samples():
    windows = extract_windows(*_copy_inputs(), heart_rate_bpm=HR)
    for window in windows:
        assert len(window.time) == 21
        assert len(window.signals["x"]) == 21


def test_n_cycles_in_window_is_correct():
    windows = extract_windows(*_copy_inputs(), heart_rate_bpm=HR)
    for window in windows:
        assert window.n_cycles_in_window == pytest.approx(2.0, rel=1e-6)


def test_same_input_produces_identical_windows():
    a = extract_windows(*_copy_inputs(), heart_rate_bpm=HR)
    b = extract_windows(*_copy_inputs(), heart_rate_bpm=HR)
    assert a == b


def test_insufficient_post_warmup_duration_raises_clear_error():
    short_time = [0.0, 0.5, 1.0]
    short_signals = {"x": [0.0, 1.0, 2.0]}
    with pytest.raises(ValueError, match="Insufficient data after warm-up"):
        remove_warmup(short_time, short_signals, heart_rate_bpm=HR)
    with pytest.raises(ValueError, match="Insufficient data after warm-up"):
        extract_windows(short_time, short_signals, heart_rate_bpm=HR)


def test_window_time_series_raises_when_no_complete_window_fits():
    # 1.9s of data, but window duration is 2.0s -> zero complete windows.
    time = [i / 10 for i in range(20)]
    signals = {"x": [float(i) for i in range(20)]}
    with pytest.raises(ValueError, match="No complete windows could be formed"):
        window_time_series(time, signals, heart_rate_bpm=HR, window_duration_s=2.0, step_duration_s=1.0)


def test_no_mutation_of_input_arrays():
    time, signals = _copy_inputs()
    time_copy = list(time)
    signal_copy = list(signals["x"])
    extract_windows(time, signals, heart_rate_bpm=HR)
    assert time == time_copy
    assert signals["x"] == signal_copy


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"window_duration_s": 0.0, "step_duration_s": 1.0},
        {"window_duration_s": -1.0, "step_duration_s": 1.0},
        {"window_duration_s": 2.0, "step_duration_s": 0.0},
        {"window_duration_s": 2.0, "step_duration_s": -1.0},
    ],
)
def test_invalid_window_or_step_duration_raises(bad_kwargs):
    time, signals = _copy_inputs()
    with pytest.raises(ValueError):
        window_time_series(time, signals, heart_rate_bpm=HR, **bad_kwargs)


def test_empty_time_array_raises():
    with pytest.raises(ValueError):
        window_time_series([], {"x": []}, heart_rate_bpm=HR, window_duration_s=2.0, step_duration_s=1.0)


def test_mismatched_signal_length_raises():
    time = [0.0, 0.1, 0.2]
    signals = {"x": [1.0, 2.0]}
    with pytest.raises(ValueError):
        window_time_series(time, signals, heart_rate_bpm=HR, window_duration_s=0.2, step_duration_s=0.1)


def test_non_monotonic_time_raises():
    time = [0.0, 0.2, 0.1, 0.3]
    signals = {"x": [0.0, 1.0, 2.0, 3.0]}
    with pytest.raises(ValueError):
        window_time_series(time, signals, heart_rate_bpm=HR, window_duration_s=0.2, step_duration_s=0.1)


def test_duplicate_time_values_raises():
    time = [0.0, 0.1, 0.1, 0.2]
    signals = {"x": [0.0, 1.0, 2.0, 3.0]}
    with pytest.raises(ValueError):
        window_time_series(time, signals, heart_rate_bpm=HR, window_duration_s=0.2, step_duration_s=0.1)


def test_non_finite_time_raises():
    time = [0.0, 0.1, float("nan"), 0.3]
    signals = {"x": [0.0, 1.0, 2.0, 3.0]}
    with pytest.raises(ValueError):
        window_time_series(time, signals, heart_rate_bpm=HR, window_duration_s=0.2, step_duration_s=0.1)


@pytest.mark.parametrize("bad_hr", [0.0, -75.0])
def test_non_positive_heart_rate_raises(bad_hr):
    time, signals = _copy_inputs()
    with pytest.raises(ValueError):
        extract_windows(time, signals, heart_rate_bpm=bad_hr)


def test_actual_phase2_simulation_output_can_be_windowed():
    result = simulate_scenario("moderate")
    signals = {"flow_ml_s": result.flow, "pressure_mmhg": result.pressure}
    windows = extract_windows(result.time, signals, heart_rate_bpm=result.scenario.heart_rate_bpm)
    assert len(windows) > 0
    for window in windows:
        assert window.n_cycles_in_window == pytest.approx(2.0, rel=1e-2)
        assert len(window.signals["flow_ml_s"]) == len(window.time)
