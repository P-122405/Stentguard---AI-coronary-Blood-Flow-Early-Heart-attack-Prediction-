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


class WardThresholds(BaseModel):
    """The alarm thresholds in use, from config/alarm_thresholds.json, sent so the view can show them."""

    warning_deviation_pct: float
    critical_deviation_pct: float
    warning_narrowing_pct: float
    critical_narrowing_pct: float
    clear_after_s: float


class WardAlarmView(BaseModel):
    id: str
    patient_id: str
    patient_name: str
    level: AlarmLevel
    raised_at: str
    cause: str
    # The metric the alarm is about, and its deviation (percent above healthy) when it was raised.
    metric: str = "Pressure drop vs healthy reference"
    value_pct: float | None = None
    acknowledged: bool
    acknowledged_at: str | None = None
    doctor_notified_at: str | None = None
    cleared_at: str | None = None
    clear_reason: str | None = None


class WardPatient(BaseModel):
    patient_id: str
    name: str
    monitoring_session_id: str
    simulation_session_id: str
    # The deployed stent's model (from the patient overview); None when the vessel has no stent record.
    stent_model: str | None = None
    # None until the patient's first frame has been produced.
    elapsed_s: float | None = None
    status: str | None = None
    pressure_drop_ratio: float | None = None
    narrowing_pct: float | None = None
    ml: WardMLClass | None = None
    trend: WardTrend | None = None
    alarm: WardAlarmView | None = None
    ratio_history: list[WardRatioPoint] = Field(default_factory=list, max_length=WARD_SPARKLINE_MAX_POINTS)


WARD_LOG_MAX_ENTRIES = 200


class WardSnapshot(BaseModel):
    running: bool
    disclaimer: str = WARD_DISCLAIMER
    generated_at: str
    thresholds: WardThresholds
    patients: list[WardPatient]
    # Active alarms only (the alarm bar and the critical banner).
    alarms: list[WardAlarmView]
    # The most recent alarms of this run, newest first, including resolved ones; at most WARD_LOG_MAX_ENTRIES.
    log: list[WardAlarmView] = Field(default_factory=list, max_length=WARD_LOG_MAX_ENTRIES)


class WardStatus(BaseModel):
    running: bool
    disclaimer: str = WARD_DISCLAIMER
    started_at: str | None = None
    patient_count: int
    viewers: int


class WardAcknowledgeResponse(BaseModel):
    alarm: WardAlarmView


class WardNotifyDoctorResponse(BaseModel):
    alarm: WardAlarmView
