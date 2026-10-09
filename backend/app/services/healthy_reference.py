"""Healthy reference for continuous monitoring (monitoring redesign).

A patient's live readings mean little without a healthy baseline next
to them. For every simulation session, a second, healthy run of the
SAME vessel is simulated alongside the patient's: same baseline radius
and length, same heart rate, same run duration and inlet conditions
(every other `ScenarioParams` field is left at the same default the
patient run uses), but 0% stenosis and no stent.

This module only builds that `ScenarioConfig`. The simulation itself
goes through exactly the same path as every other session --
`simulation_session._run_scenario` -> `simulation.stentguard_sim
.scenarios.presets.simulate` -- so no physics is implemented in
`backend/`. The reference is a simulated comparator, never a real
patient, and is labelled `REFERENCE_LABEL` everywhere it is shown.
"""
from __future__ import annotations

from backend.app.schemas.scenario import ScenarioConfig, StenosisConfig, StentConfig

REFERENCE_LABEL = "Healthy reference (simulated)"
REFERENCE_TAG = "healthy-reference"


def healthy_reference_config(config: ScenarioConfig) -> ScenarioConfig:
    """The healthy counterpart of `config`: identical except for 0%
    stenosis and no stent. The stenosis length is kept (it has no
    effect at 0% narrowing, but must stay within the vessel's length
    for `ScenarioConfig`/`ScenarioParams` validation)."""
    return config.model_copy(
        update={
            "id": f"{config.id}--{REFERENCE_TAG}",
            "label": REFERENCE_LABEL,
            "stenosis": StenosisConfig(severity_pct=0.0, length_mm=config.stenosis.length_mm),
            "stent": StentConfig(present=False),
            "tags": [REFERENCE_TAG],
        }
    )
