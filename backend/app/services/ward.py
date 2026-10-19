"""Ward monitor: every patient with a deployed stent, monitored at once.

The ward starts one monitoring session per patient, through the same start path
the single-patient view uses, and marks each session's runner as ward-owned. The
runners do the simulation and the comparison; the ward only reads their latest
frames, builds a compact summary at about 4 Hz, and runs the alarm engine on
each patient's comparison status.

Alarm rules (decisions, kept here so they are easy to find):
- "deviating" raises a warning; "significantly deviating" raises a critical alarm.
- A patient already in one of those states when the ward starts raises the alarm at start.
- A worsening (warning to critical) clears the old alarm as "escalated" and raises a new
  one, even if the warning was acknowledged.
- An improvement clears the alarm. If the patient is still deviating, a new warning is raised
  for the remaining condition (so critical to deviating clears the critical and raises a warning).
- Returning to the healthy range clears the alarm as "returned to healthy range".
- An acknowledged alarm stays on screen while its condition lasts; it only stops the sound.
- Hysteresis: escalation acts at once, but an improvement (a milder state) must hold for
  `clear_after_s` simulated seconds before the alarm clears or drops a level. A patient
  hovering at a threshold therefore does not flicker between states. The thresholds and
  the hold come from config/alarm_thresholds.json.
- A doctor can be notified about an active alarm. Nothing is sent: it is logged with a timestamp.
- The alarm log keeps the last WARD_LOG_MAX_ENTRIES alarms of the run, newest first.
"""

from __future__ import annotations

import asyncio
import math
import time
import uuid
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from backend.app.schemas.monitoring import PatientOverviewEntry
from backend.app.schemas.ward import (
    WARD_DISCLAIMER,
    WARD_LOG_MAX_ENTRIES,
    WARD_SPARKLINE_MAX_POINTS,
    WardAlarmView,
    WardMLClass,
    WardPatient,
    WardRatioPoint,
    WardSnapshot,
    WardStatus,
    WardThresholds,
    WardTrend,
)
from backend.app.services.alarm_thresholds import ALARM_THRESHOLDS
from backend.app.services.monitoring_repository import MonitoringRepository
from backend.app.services.simulation_session import SimulationSessionStore
from backend.app.services.simulation_stream import runner_for

WARD_IDLE_TIMEOUT_S = 60.0
WARD_TICK_S = 0.25
SPARKLINE_WINDOW_S = 60.0

LEVEL_FOR_STATUS = {"deviating": "warning", "significantly deviating": "critical"}
LEVEL_RANK = {"warning": 1, "critical": 2}

EVENT_RAISED = "ward_alarm_raised"
EVENT_ACKNOWLEDGED = "ward_alarm_acknowledged"
EVENT_CLEARED = "ward_alarm_cleared"
EVENT_DOCTOR_NOTIFIED = "ward_doctor_notified"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _thresholds() -> WardThresholds:
    return WardThresholds(
        warning_deviation_pct=ALARM_THRESHOLDS.warning_deviation_pct,
        critical_deviation_pct=ALARM_THRESHOLDS.critical_deviation_pct,
        warning_narrowing_pct=ALARM_THRESHOLDS.warning_narrowing_pct,
        critical_narrowing_pct=ALARM_THRESHOLDS.critical_narrowing_pct,
        clear_after_s=ALARM_THRESHOLDS.clear_after_s,
    )


@dataclass
class Alarm:
    id: str
    patient_id: str
    patient_name: str
    level: str
    raised_at: str
    cause: str
    monitoring_session_id: str | None
    value_pct: float | None = None
    acknowledged: bool = False
    acknowledged_at: str | None = None
    doctor_notified_at: str | None = None
    cleared_at: str | None = None
    clear_reason: str | None = None

    def view(self) -> WardAlarmView:
        return WardAlarmView(
            id=self.id,
            patient_id=self.patient_id,
            patient_name=self.patient_name,
            level=self.level,
            raised_at=self.raised_at,
            cause=self.cause,
            value_pct=self.value_pct,
            acknowledged=self.acknowledged,
            acknowledged_at=self.acknowledged_at,
            doctor_notified_at=self.doctor_notified_at,
            cleared_at=self.cleared_at,
            clear_reason=self.clear_reason,
        )


AlarmSink = Callable[[Alarm, str, str], None]


class AlarmEngine:
    """Pure alarm logic: decides when to raise, escalate, acknowledge and clear.
    Each change is passed to `sink` (event type and a message) so it can be recorded."""

    def __init__(self, sink: AlarmSink | None = None, clear_after_s: float = ALARM_THRESHOLDS.clear_after_s) -> None:
        self._sink = sink
        self._clear_after_s = clear_after_s
        self._active: dict[str, Alarm] = {}
        self._last_status: dict[str, str] = {}
        # Per patient: the milder status an improvement is holding at, and the simulated time it began.
        self._improving: dict[str, tuple[str, float]] = {}
        self.history: deque[Alarm] = deque(maxlen=WARD_LOG_MAX_ENTRIES)

    def active_for(self, patient_id: str) -> Alarm | None:
        return self._active.get(patient_id)

    def active_alarms(self) -> list[Alarm]:
        return sorted(self._active.values(), key=lambda a: (-LEVEL_RANK[a.level], a.raised_at))

    def log(self) -> list[Alarm]:
        """Every alarm of this run still in the log, newest first (active and resolved)."""
        return list(reversed(self.history))

    def update(
        self,
        patient_id: str,
        patient_name: str,
        status: str,
        monitoring_session_id: str | None,
        at_s: float | None = None,
        deviation_pct: float | None = None,
    ) -> None:
        """Feed one patient's current comparison status.

        `at_s` is the reading's simulated time, used for the hysteresis hold. `deviation_pct` is
        the deviation at this reading, recorded on a new alarm. Without `at_s` nothing is held."""
        previous = self._last_status.get(patient_id)
        self._last_status[patient_id] = status
        desired = LEVEL_FOR_STATUS.get(status)
        active = self._active.get(patient_id)
        desired_rank = LEVEL_RANK[desired] if desired is not None else 0
        active_rank = LEVEL_RANK[active.level] if active is not None else 0

        if desired_rank < active_rank and at_s is not None and self._clear_after_s > 0:
            # An improvement: the milder state has to hold before the alarm clears or drops a level.
            held = self._improving.get(patient_id)
            if held is None or held[0] != status:
                self._improving[patient_id] = (status, at_s)
                return
            if at_s - held[1] < self._clear_after_s:
                return
        self._improving.pop(patient_id, None)
        self._apply(patient_id, patient_name, desired, status, previous, monitoring_session_id, deviation_pct)

    def _apply(
        self,
        patient_id: str,
        patient_name: str,
        desired: str | None,
        status: str,
        previous: str | None,
        monitoring_session_id: str | None,
        deviation_pct: float | None,
    ) -> None:
        active = self._active.get(patient_id)
        if desired is None:
            if active is not None:
                self._clear(active, "returned to healthy range")
            return
        if active is not None and active.level == desired:
            return

        if previous is None:
            # First reading of this run: the patient was already in this state when the ward started.
            cause = f"{status[:1].upper()}{status[1:]} at ward start"
        else:
            cause = f"from {previous} to {status}"
        if active is not None:
            worse = LEVEL_RANK[desired] > LEVEL_RANK[active.level]
            self._clear(active, "escalated" if worse else "improved")
        self._raise(patient_id, patient_name, desired, cause, monitoring_session_id, deviation_pct)

    def notify_doctor(self, alarm_id: str) -> Alarm:
        """Logs that a doctor was notified about an active alarm. No message is sent."""
        for alarm in self._active.values():
            if alarm.id == alarm_id:
                if alarm.doctor_notified_at is None:
                    alarm.doctor_notified_at = _now_iso()
                    self._emit(
                        alarm,
                        EVENT_DOCTOR_NOTIFIED,
                        f"{alarm.level} alarm for {alarm.patient_name}: doctor notified (simulated, no message sent)",
                    )
                return alarm
        raise LookupError(alarm_id)

    def acknowledge(self, alarm_id: str) -> Alarm:
        for alarm in self._active.values():
            if alarm.id == alarm_id:
                if not alarm.acknowledged:
                    alarm.acknowledged = True
                    alarm.acknowledged_at = _now_iso()
                    self._emit(alarm, EVENT_ACKNOWLEDGED, f"{alarm.level} alarm acknowledged by a user")
                return alarm
        raise LookupError(alarm_id)

    def clear_all(self, reason: str) -> None:
        for alarm in list(self._active.values()):
            self._clear(alarm, reason)

    def _raise(
        self,
        patient_id: str,
        patient_name: str,
        level: str,
        cause: str,
        monitoring_session_id: str | None,
        deviation_pct: float | None,
    ) -> Alarm:
        alarm = Alarm(
            id=str(uuid.uuid4()),
            patient_id=patient_id,
            patient_name=patient_name,
            level=level,
            raised_at=_now_iso(),
            cause=cause,
            monitoring_session_id=monitoring_session_id,
            value_pct=deviation_pct,
        )
        self._active[patient_id] = alarm
        self.history.append(alarm)
        self._emit(alarm, EVENT_RAISED, f"{level} alarm for {patient_name}: {cause} (simulated)")
        return alarm

    def _clear(self, alarm: Alarm, reason: str) -> None:
        alarm.cleared_at = _now_iso()
        alarm.clear_reason = reason
        self._active.pop(alarm.patient_id, None)
        self._emit(alarm, EVENT_CLEARED, f"{alarm.level} alarm for {alarm.patient_name} cleared: {reason}")

    def _emit(self, alarm: Alarm, event_type: str, message: str) -> None:
        if self._sink is not None:
            self._sink(alarm, event_type, message)


@dataclass
class _Member:
    patient_id: str
    name: str
    monitoring_session_id: str
    simulation_session_id: str
    stent_model: str | None
    ratio_points: deque[tuple[float, float]] = field(default_factory=deque)


def _downsample(points: list[WardRatioPoint], max_points: int) -> list[WardRatioPoint]:
    if len(points) <= max_points:
        return points
    stride = math.ceil(len(points) / max_points)
    return points[::stride][:max_points]


def _frame_fields(frame: dict[str, Any] | None) -> dict[str, Any]:
    """Pull the summary fields out of one stream frame (the comparison block is the source)."""
    if frame is None:
        return {}
    comparison = frame.get("comparison") or {}
    progression = comparison.get("progression") or {}
    summary = comparison.get("summary") or {}
    trend = comparison.get("trend") or {}
    narrowing = progression.get("residual_stenosis_pct")
    if narrowing is None:
        narrowing = summary.get("patient_stenosis_pct")
    return {
        "elapsed_s": frame.get("t"),
        "status": comparison.get("status"),
        "pressure_drop_ratio": comparison.get("pressure_drop_ratio"),
        "narrowing_pct": narrowing,
        "ml": WardMLClass(
            flow_state=comparison.get("ml_flow_state"),
            confidence=comparison.get("ml_confidence"),
        ),
        "trend": WardTrend(
            direction=trend.get("direction"),
            seconds_to_next_threshold=trend.get("seconds_to_next_threshold"),
        ),
    }


class WardMonitor:
    """Owns the ward's patient sessions, the 4 Hz summary, and the alarm engine."""

    def __init__(self) -> None:
        self.running = False
        self.started_at: str | None = None
        self.version = 0
        self._members: list[_Member] = []
        self._store: SimulationSessionStore | None = None
        self._monitoring: MonitoringRepository | None = None
        self._engine = AlarmEngine(sink=self._record)
        self._task: asyncio.Task | None = None
        self._viewers = 0
        self._idle_since: float = time.monotonic()
        self._snapshot: WardSnapshot | None = None

    # -- recording ---------------------------------------------------------

    def _record(self, alarm: Alarm, event_type: str, message: str) -> None:
        if self._monitoring is None or alarm.monitoring_session_id is None:
            return
        severity = alarm.level if event_type != EVENT_CLEARED else "info"
        self._monitoring.record_event(
            session_id=alarm.monitoring_session_id,
            event_type=event_type,
            severity=severity,
            message=message,
        )

    # -- lifecycle ---------------------------------------------------------

    async def start(
        self,
        entries: list[PatientOverviewEntry],
        monitoring: MonitoringRepository,
        start_patient_session: Callable[[str], str],
        store: SimulationSessionStore,
    ) -> None:
        """Start one monitored session per patient with a deployed stent.

        `start_patient_session` starts a monitoring session through the single-patient
        start path and returns its simulation session id."""
        if self.running:
            return
        self._store = store
        self._monitoring = monitoring
        # A new run starts with no memory of the last one, so its first reading is read as "at ward start".
        self._engine = AlarmEngine(sink=self._record)
        members: list[_Member] = []
        try:
            for entry in entries:
                if not entry.monitorable or entry.vessel_id is None:
                    continue
                row = monitoring.create_session(
                    patient_id=entry.patient_id,
                    procedure_id=entry.procedure_id,
                    scenario_id=None,
                    simulation_session_id=None,
                    vessel_id=entry.vessel_id,
                )
                simulation_session_id = start_patient_session(row["session_id"])
                runner = runner_for(simulation_session_id, store)
                runner.ward_owned = True
                runner.start()
                members.append(
                    _Member(
                        patient_id=entry.patient_id,
                        name=entry.label,
                        monitoring_session_id=row["session_id"],
                        simulation_session_id=simulation_session_id,
                        stent_model=entry.stent_model,
                    )
                )
        except Exception:
            self._members = members
            self.stop(reason="ward start failed")
            raise
        self._members = members
        self.running = True
        self.started_at = _now_iso()
        self._idle_since = time.monotonic()
        self.version += 1
        self._task = asyncio.ensure_future(self._tick_loop())

    def stop(self, reason: str = "stopped by a user") -> None:
        if not self.running and not self._members:
            return
        self.running = False
        if self._task is not None:
            self._task.cancel()
            self._task = None
        for member in self._members:
            runner = runner_for(member.simulation_session_id, self._store) if self._store else None
            if runner is not None:
                runner.ward_owned = False
                runner.stop()
            if self._monitoring is not None:
                row = self._monitoring.get_session(member.monitoring_session_id)
                if row["status"] == "running":
                    self._monitoring.stop_session(member.monitoring_session_id)
        self._engine.clear_all(reason)
        self._members = []
        self._snapshot = None
        self.version += 1

    # -- viewers and the idle timeout -------------------------------------

    def viewer_connected(self) -> None:
        self._viewers += 1

    def viewer_disconnected(self) -> None:
        self._viewers = max(0, self._viewers - 1)
        if self._viewers == 0:
            self._idle_since = time.monotonic()

    @property
    def viewers(self) -> int:
        return self._viewers

    # -- acknowledgement ---------------------------------------------------

    def acknowledge(self, alarm_id: str) -> WardAlarmView:
        alarm = self._engine.acknowledge(alarm_id)
        self.version += 1
        return alarm.view()

    def notify_doctor(self, alarm_id: str) -> WardAlarmView:
        alarm = self._engine.notify_doctor(alarm_id)
        self.version += 1
        return alarm.view()

    # -- summary -----------------------------------------------------------

    async def _tick_loop(self) -> None:
        while self.running:
            self.tick()
            await asyncio.sleep(WARD_TICK_S)

    def tick(self, now: float | None = None) -> None:
        """One summary pass: read each runner's latest frame, feed the alarm engine, build the snapshot."""
        now = time.monotonic() if now is None else now
        if self._viewers == 0 and now - self._idle_since >= WARD_IDLE_TIMEOUT_S:
            self.stop(reason=f"no ward viewer for {int(WARD_IDLE_TIMEOUT_S)} s")
            return
        patients: list[WardPatient] = []
        for member in self._members:
            runner = runner_for(member.simulation_session_id, self._store)
            frame = runner.latest
            fields = _frame_fields(frame)
            ratio = fields.get("pressure_drop_ratio")
            t = fields.get("elapsed_s")
            if fields.get("status") is not None:
                self._engine.update(
                    member.patient_id,
                    member.name,
                    fields["status"],
                    member.monitoring_session_id,
                    at_s=t,
                    deviation_pct=None if ratio is None else (ratio - 1) * 100,
                )
            if ratio is not None and t is not None:
                member.ratio_points.append((t, ratio))
                while member.ratio_points and t - member.ratio_points[0][0] > SPARKLINE_WINDOW_S:
                    member.ratio_points.popleft()
            points = _downsample(
                [WardRatioPoint(t=p[0], ratio=p[1]) for p in member.ratio_points],
                WARD_SPARKLINE_MAX_POINTS,
            )
            alarm = self._engine.active_for(member.patient_id)
            patients.append(
                WardPatient(
                    patient_id=member.patient_id,
                    name=member.name,
                    monitoring_session_id=member.monitoring_session_id,
                    simulation_session_id=member.simulation_session_id,
                    stent_model=member.stent_model,
                    alarm=alarm.view() if alarm is not None else None,
                    ratio_history=points,
                    **{k: v for k, v in fields.items()},
                )
            )
        self._snapshot = WardSnapshot(
            running=self.running,
            disclaimer=WARD_DISCLAIMER,
            generated_at=_now_iso(),
            thresholds=_thresholds(),
            patients=patients,
            alarms=[a.view() for a in self._engine.active_alarms()],
            log=[a.view() for a in self._engine.log()],
        )
        self.version += 1

    def snapshot(self) -> WardSnapshot:
        if self._snapshot is not None:
            return self._snapshot
        return WardSnapshot(
            running=self.running,
            generated_at=_now_iso(),
            thresholds=_thresholds(),
            patients=[],
            alarms=[],
            log=[],
        )

    def status(self) -> WardStatus:
        return WardStatus(
            running=self.running,
            started_at=self.started_at,
            patient_count=len(self._members),
            viewers=self._viewers,
        )


_ward: WardMonitor | None = None


def get_ward_monitor() -> WardMonitor:
    global _ward
    if _ward is None:
        _ward = WardMonitor()
    return _ward


def reset_ward_monitor() -> None:
    """Test-only hook: stop the ward (if running) and drop its state."""
    global _ward
    if _ward is not None:
        _ward.stop(reason="ward reset")
    _ward = None
