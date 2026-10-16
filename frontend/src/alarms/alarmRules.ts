/**
 * Pure rules the ward view uses to order tiles, pick which alarms are new, and decide
 * whether the sound is silenced. Nothing here decides whether an alarm is raised: the
 * backend's alarm engine does that (backend/app/services/ward.py). These functions only
 * read the alarms the summary already carries.
 */
import type { WardAlarmLevel, WardAlarmView, WardPatient } from "../api/wardTypes";

/** "Silence all" mutes sound only (chimes and the repeating tone) for this long. */
export const SILENCE_DURATION_MS = 120_000;

export const LEVEL_LABEL: Record<WardAlarmLevel, string> = {
  warning: "Warning",
  critical: "Critical",
};

const LEVEL_RANK: Record<WardAlarmLevel, number> = { warning: 1, critical: 2 };

export function alarmRank(alarm: WardAlarmView | null | undefined): number {
  return alarm ? LEVEL_RANK[alarm.level] : 0;
}

export function isUnacknowledged(alarm: WardAlarmView | null | undefined): boolean {
  return alarm !== null && alarm !== undefined && !alarm.acknowledged;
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

/** True while a silence is running at `nowMs`. */
export function isSilenced(silencedUntilMs: number | null, nowMs: number): boolean {
  return silencedUntilMs !== null && nowMs < silencedUntilMs;
}

/** The repeating urgent tone runs while an unacknowledged critical exists and sound is not silenced. */
export function shouldRepeatUrgentTone(
  alarms: WardAlarmView[],
  silencedUntilMs: number | null,
  nowMs: number
): boolean {
  return hasUnacknowledgedCritical(alarms) && !isSilenced(silencedUntilMs, nowMs);
}

export function silenceRemainingSeconds(silencedUntilMs: number, nowMs: number): number {
  return Math.max(0, Math.ceil((silencedUntilMs - nowMs) / 1000));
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
