"""Scenario configuration for the StentGuard physics-inspired simulator.

All fields are in clinical/display units (mm, mmHg, mL/s, bpm) — the
``ScenarioParams`` object is converted to SI once, at the top of
``solver.run_simulation`` (see ``units.py``).

Every default below is tagged with its provenance, per the Phase 2
requirement to never imply a value is a clinical measurement:

  LITERATURE-INSPIRED  — order-of-magnitude value drawn from commonly
                         cited hemodynamics literature; not fit to any
                         patient or dataset; exact citation TO BE SOURCED.
  MODEL ASSUMPTION     — chosen for numerical/behavioral convenience
                         (e.g. keeping flow positive), not derived from
                         any source.
  SYNTHETIC EXPERIMENT — illustrative value for demonstrating the
                         simulator/classification pipeline; arbitrary
                         beyond "physically plausible order of magnitude".
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScenarioParams:
    name: str

    # --- geometry (mm) ---
    stenosis_percentage: float
    baseline_radius_mm: float = 2.0          # LITERATURE-INSPIRED (typical epicardial coronary
                                              # order-of-magnitude radius; TO BE SOURCED).
                                              # Calibrated 2026-08-23 (Phase 2 calibration study,
                                              # Candidate A) from 1.5 -> 2.0 so illustrative
                                              # stenosis-throat velocities stay visually plausible
                                              # (see docs/mathematical_model.md, Calibration section).
    vessel_length_mm: float = 40.0           # SYNTHETIC EXPERIMENT (illustrative vessel length)
    stenosis_length_mm: float = 6.0          # SYNTHETIC EXPERIMENT (illustrative lesion length)

    # --- pulsatile waveform ---
    heart_rate_bpm: float = 75.0             # LITERATURE-INSPIRED (typical resting adult heart rate)
    mean_flow_ml_s: float = 2.0              # SYNTHETIC EXPERIMENT (illustrative mean coronary flow).
                                              # Calibrated 2026-08-23 (Phase 2 calibration study,
                                              # Candidate A) from 4.0 -> 2.0, paired with the radius
                                              # change above, for the same reason.
    waveform_amplitude: float = 0.4          # MODEL ASSUMPTION (keeps Q(t) > 0 with margin; 0 <= A < 1)

    # --- simulation time grid ---
    duration_s: float = 10.0                 # SYNTHETIC EXPERIMENT
    timestep_s: float = 0.01                 # MODEL ASSUMPTION (resolves systolic peak at all MVP heart rates)

    # --- boundary / fluid properties ---
    reference_pressure_mmhg: float = 60.0    # MODEL ASSUMPTION (illustrative fixed outlet/reference pressure)
    blood_viscosity_pa_s: float = 3.5e-3     # LITERATURE-INSPIRED (typical whole-blood viscosity ~3-4 cP;
                                              # TO BE SOURCED for a pinned citation)

    def __post_init__(self) -> None:
        _require(self.baseline_radius_mm > 0, "baseline_radius_mm must be > 0")
        _require(self.vessel_length_mm > 0, "vessel_length_mm must be > 0")
        _require(self.stenosis_length_mm > 0, "stenosis_length_mm must be > 0")
        _require(
            self.stenosis_length_mm <= self.vessel_length_mm,
            "stenosis_length_mm cannot exceed vessel_length_mm",
        )
        _require(self.heart_rate_bpm > 0, "heart_rate_bpm must be > 0")
        _require(self.mean_flow_ml_s > 0, "mean_flow_ml_s must be > 0")
        _require(
            0.0 <= self.waveform_amplitude < 1.0,
            "waveform_amplitude must satisfy 0 <= amplitude < 1 (guarantees Q(t) > 0)",
        )
        _require(self.duration_s > 0, "duration_s must be > 0")
        _require(self.timestep_s > 0, "timestep_s must be > 0")
        _require(
            self.timestep_s <= self.duration_s,
            "timestep_s cannot exceed duration_s",
        )
        _require(self.blood_viscosity_pa_s > 0, "blood_viscosity_pa_s must be > 0")
        _require(
            0.0 <= self.stenosis_percentage < 100.0,
            "stenosis_percentage must satisfy 0 <= stenosis_percentage < 100 "
            "(100% complete occlusion is not representable by this reduced-order model)",
        )


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)
