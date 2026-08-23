"""Invalid inputs must raise a clear ValueError, never silently produce
NaN/Inf or an incorrect result."""
import pytest

from simulation.stentguard_sim.parameters import ScenarioParams

VALID = dict(
    name="t",
    stenosis_percentage=25.0,
    baseline_radius_mm=1.5,
    vessel_length_mm=40.0,
    stenosis_length_mm=6.0,
    heart_rate_bpm=75.0,
    mean_flow_ml_s=4.0,
    waveform_amplitude=0.4,
    duration_s=1.0,
    timestep_s=0.01,
    reference_pressure_mmhg=60.0,
    blood_viscosity_pa_s=3.5e-3,
)


def _with(**overrides):
    return {**VALID, **overrides}


@pytest.mark.parametrize(
    "overrides",
    [
        dict(baseline_radius_mm=-1.0),
        dict(baseline_radius_mm=0.0),
        dict(vessel_length_mm=-10.0),
        dict(vessel_length_mm=0.0),
        dict(stenosis_length_mm=-1.0),
        dict(stenosis_length_mm=0.0),
        dict(stenosis_length_mm=100.0, vessel_length_mm=40.0),  # stenosis longer than vessel
        dict(heart_rate_bpm=-60.0),
        dict(heart_rate_bpm=0.0),
        dict(timestep_s=-0.01),
        dict(timestep_s=0.0),
        dict(timestep_s=10.0, duration_s=1.0),  # timestep exceeds duration
        dict(duration_s=-5.0),
        dict(duration_s=0.0),
        dict(stenosis_percentage=-5.0),
        dict(stenosis_percentage=100.0),
        dict(stenosis_percentage=150.0),
        dict(mean_flow_ml_s=-1.0),
        dict(mean_flow_ml_s=0.0),
        dict(waveform_amplitude=-0.1),
        dict(waveform_amplitude=1.0),
        dict(waveform_amplitude=1.5),
        dict(blood_viscosity_pa_s=-1.0),
        dict(blood_viscosity_pa_s=0.0),
    ],
)
def test_invalid_scenario_parameters_raise_value_error(overrides):
    with pytest.raises(ValueError):
        ScenarioParams(**_with(**overrides))


def test_valid_scenario_parameters_do_not_raise():
    ScenarioParams(**VALID)  # should not raise
