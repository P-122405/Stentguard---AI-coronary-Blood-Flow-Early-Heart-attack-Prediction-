/**
 * Pure rules the ward view uses to order tiles and the critical stack, pick which alarms are
 * new, decide whether the repeating tone runs, and filter the alarm log. Nothing here decides
 * whether an alarm is raised: the backend's alarm engine does that (backend/app/services/ward.py),
 * including the hysteresis that stops it flickering. These functions only read what the summary carries.
 */
import type { WardAlarmLevel, WardAlarmView, WardPatient } from "../api/wardTypes";
import { deviationPct } from "../wardStatus";

export const LEVEL_LABEL: Record<WardAlarmLevel, string> = {
  warning: "Warning",
  critical: "Critical",
};

/** The log shows at most this many entries, newest first. The backend keeps the same cap. */
export const LOG_MAX_ENTRIES = 200;

const LEVEL_RANK: Record<WardAlarmLevel, number> = { warning: 1, critical: 2 };

export type AlarmStatus = "active" | "acknowledged" | "resolved";

export const STATUS_LABEL: Record<AlarmStatus, string> = {
  active: "Active",
  acknowledged: "Acknowledged",
  resolved: "Resolved",
};

export function alarmRank(alarm: WardAlarmView | null | undefined): number {
  return alarm ? LEVEL_RANK[alarm.level] : 0;
}

export function isUnacknowledged(alarm: WardAlarmView | null | undefined): boolean {
  return alarm !== null && alarm !== undefined && !alarm.acknowledged;
}

/** Active (not yet resolved), acknowledged or not. Resolved alarms carry a cleared time. */
export function alarmStatusOf(alarm: WardAlarmView): AlarmStatus {
  if (alarm.cleared_at !== null) return "resolved";
  return alarm.acknowledged ? "acknowledged" : "active";
}

/** Most severe alarm first; within a level, unacknowledged first; then by name. Returns a new array. */
export function sortWardTiles(patients: WardPatient[]): WardPatient[] {
  return [...patients].sort((a, b) => {
    const byLevel = alarmRank(b.alarm) - alarmRank(a.alarm);
    if (byLevel !== 0) return byLevel;
    const byAck = Number(isUnacknowledged(b.alarm)) - Number(isUnacknowledged(a.alarm));
    if (byAck !== 0) return byAck;
    return a.name.localeCompare(b.name);
  });
}

/**
 * The critical banner's stack: active critical alarms, worst first. "Worst" is the patient's
 * current deviation from the healthy reference, highest first. Ties go to the earlier alarm.
 */
export function criticalStack(alarms: WardAlarmView[], patients: WardPatient[]): WardAlarmView[] {
  const deviationFor = (alarm: WardAlarmView): number => {
    const patient = patients.find((p) => p.patient_id === alarm.patient_id);
    const pct = deviationPct(patient?.pressure_drop_ratio ?? null);
    return pct ?? Number.NEGATIVE_INFINITY;
  };
  return alarms
    .filter((alarm) => alarm.level === "critical" && alarmStatusOf(alarm) !== "resolved")
    .map((alarm) => ({ alarm, deviation: deviationFor(alarm) }))
    .sort((a, b) => b.deviation - a.deviation || a.alarm.raised_at.localeCompare(b.alarm.raised_at))
    .map((entry) => entry.alarm);
}

/** Alarms whose id has not been seen before. The sound layer plays for these exactly once. */
export function newAlarms(alarms: WardAlarmView[], seen: ReadonlySet<string>): WardAlarmView[] {
  return alarms.filter((alarm) => !seen.has(alarm.id));
}

export function hasUnacknowledgedCritical(alarms: WardAlarmView[]): boolean {
  return alarms.some((alarm) => alarm.level === "critical" && !alarm.acknowledged);
}

export function hasUnacknowledged(alarms: WardAlarmView[]): boolean {
  return alarms.some((alarm) => !alarm.acknowledged);
}

/** The repeating urgent tone runs while an unacknowledged critical exists and sound is not muted. */
export function shouldRepeatUrgentTone(alarms: WardAlarmView[], muted: boolean): boolean {
  return !muted && hasUnacknowledgedCritical(alarms);
}

export type LogFilter = "active" | "all";

/** The log rows to show: newest first, capped, and optionally only alarms that are not resolved. */
export function filterLog(entries: WardAlarmView[], filter: LogFilter): WardAlarmView[] {
  const capped = entries.slice(0, LOG_MAX_ENTRIES);
  return filter === "active" ? capped.filter((alarm) => alarmStatusOf(alarm) !== "resolved") : capped;
}

/** "42 s", "3 min 5 s" or "1 h 4 min": how long since an alarm started, for the banner. */
export function formatElapsed(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / 1000));
  if (totalSeconds < 60) return `${totalSeconds} s`;
  const minutes = Math.floor(totalSeconds / 60);
  if (minutes < 60) return `${minutes} min ${totalSeconds % 60} s`;
  return `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** The sentence a screen reader hears when an alarm is raised. */
export function announcementFor(alarm: WardAlarmView): string {
  return `${LEVEL_LABEL[alarm.level]} alarm, ${alarm.patient_name}: ${alarm.cause}`;
}

/** Shown in the tile where the backend has no reading yet. */
export function tileStatusText(patient: WardPatient): string {
  if (patient.elapsed_s === null) return "Waiting for the first reading";
  return patient.status ?? "No status yet";
}
