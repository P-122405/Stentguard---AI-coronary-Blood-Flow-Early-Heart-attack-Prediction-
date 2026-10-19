"""Patient detail history: the rolling series one simulation session publishes (see
`backend/app/services/simulation_stream.py`). Every value is computed from the session's own frames
there; nothing is computed in the schema. The live stream builds the same point shape on the frontend,
so history and live data plot together.
"""

from __future__ import annotations

from pydantic import BaseModel

from backend.app.schemas.simulation import ComparisonStatus

class SimulationHistoryPoint(BaseModel):
    t: float
    """Simulated seconds since the session started."""
    at: str
    """Backend publish time (ISO 8601, UTC). Live points, history and alarms all use this clock."""
    patient_pressure_drop_mmhg: float
    reference_pressure_drop_mmhg: float
    pressure_drop_ratio: float
    status: ComparisonStatus
    ml_flow_state: str | None = None
    ml_agrees_with_status: bool | None = None
    """Whether the ML class and the physics status are in the same band (`ComparisonFrame.ml_agrees_with_status`)."""
    patient_flow_ml_s: float
    reference_flow_ml_s: float | None = None
    patient_velocity_m_s: float | None = None
    reference_velocity_m_s: float | None = None


class SimulationBeatPoint(BaseModel):
    """One cardiac cycle: the mean, minimum and maximum of each quantity over the frames published in it.
    Plotted as a line with a min-max band, so the pulse is shown without the raw 4 Hz sampling noise."""

    index: int
    """Cycle number since the session started."""
    t: float
    """Simulated time at the middle of the cycle."""
    at: str
    """Backend publish time of the last frame in the cycle."""
    period_s: float
    sample_count: int
    status: ComparisonStatus
    pressure_drop_ratio_mean: float | None = None
    patient_pressure_drop_mmhg_mean: float | None = None
    patient_pressure_drop_mmhg_min: float | None = None
    patient_pressure_drop_mmhg_max: float | None = None
    reference_pressure_drop_mmhg_mean: float | None = None
    reference_pressure_drop_mmhg_min: float | None = None
    reference_pressure_drop_mmhg_max: float | None = None
    patient_flow_ml_s_mean: float | None = None
    patient_flow_ml_s_min: float | None = None
    patient_flow_ml_s_max: float | None = None
    reference_flow_ml_s_mean: float | None = None
    reference_flow_ml_s_min: float | None = None
    reference_flow_ml_s_max: float | None = None
    patient_velocity_m_s_mean: float | None = None
    patient_velocity_m_s_min: float | None = None
    patient_velocity_m_s_max: float | None = None
    reference_velocity_m_s_mean: float | None = None
    reference_velocity_m_s_min: float | None = None
    reference_velocity_m_s_max: float | None = None


class SimulationHistoryResponse(BaseModel):
    session_id: str
    sample_interval_s: float
    window_s: float
    points: list[SimulationHistoryPoint]
    beats: list[SimulationBeatPoint] = []
