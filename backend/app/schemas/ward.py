"""Ward monitor schemas: the summary sent to the ward view, and the alarms it shows.

Every value here is taken from the session runners' frames or from the alarm
engine. Nothing is computed in the frontend.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

WARD_DISCLAIMER = (
    "Simulated ward: synthetic patients, simulated alarms, not a clinical alarm system."
)

WARD_SPARKLINE_MAX_POINTS = 60

AlarmLevel = Literal["warning", "critical"]


class WardRatioPoint(BaseModel):
    """One point of the pressure-drop ratio sparkline (simulated seconds)."""

    t: float
    ratio: float


class WardMLClass(BaseModel):
    flow_state: str | None = None
    confidence: float | None = None


class WardTrend(BaseModel):
    direction: str | None = None
    seconds_to_next_threshold: float | None = None


class WardAlarmView(BaseModel):
    id: str
    patient_id: str
    patient_name: str
    level: AlarmLevel
    raised_at: str
    cause: str
    acknowledged: bool
    acknowledged_at: str | None = None
    cleared_at: str | None = None
    clear_reason: str | None = None


class WardPatient(BaseModel):
    patient_id: str
    name: str
    monitoring_session_id: str
    simulation_session_id: str
    # None until the patient's first frame has been produced.
    elapsed_s: float | None = None
    status: str | None = None
    pressure_drop_ratio: float | None = None
    narrowing_pct: float | None = None
    ml: WardMLClass | None = None
    trend: WardTrend | None = None
    alarm: WardAlarmView | None = None
    ratio_history: list[WardRatioPoint] = Field(default_factory=list, max_length=WARD_SPARKLINE_MAX_POINTS)


class WardSnapshot(BaseModel):
    running: bool
    disclaimer: str = WARD_DISCLAIMER
    generated_at: str
    patients: list[WardPatient]
    alarms: list[WardAlarmView]


class WardStatus(BaseModel):
    running: bool
    disclaimer: str = WARD_DISCLAIMER
    started_at: str | None = None
    patient_count: int
    viewers: int


class WardAcknowledgeResponse(BaseModel):
    alarm: WardAlarmView
