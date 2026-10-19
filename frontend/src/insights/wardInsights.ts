/**
 * Ward-level insights, from the ward summary the view already holds: how many patients are in each
 * status, which critical alarm has waited longest without acknowledgement, and whose deviation is rising
 * fastest. Pure and deterministic, like patientInsights.ts. No new stream.
 */
import type { WardAlarmView, WardPatient } from "../api/wardTypes";
import { formatElapsed } from "../alarms/alarmRules";
import { badgeFor, deviationPct } from "../wardStatus";
import { isRising, risingFit } from "./rising";

export interface StatusCounts {
  critical: number;
  warning: number;
  normal: number;
  noReading: number;
}

/** How many patients are in each status, from the status the backend sent for each. */
export function statusCounts(patients: ReadonlyArray<WardPatient>): StatusCounts {
  const counts: StatusCounts = { critical: 0, warning: 0, normal: 0, noReading: 0 };
  for (const patient of patients) {
    const badge = badgeFor(patient.status);
    if (badge === "no-reading") counts.noReading += 1;
    else counts[badge] += 1;
  }
  return counts;
}

/** "1 Critical · 3 Warning · 4 Normal": the non-zero counts, most severe first. */
export function formatStatusCounts(counts: StatusCounts): string {
  const parts: string[] = [];
  if (counts.critical > 0) parts.push(`${counts.critical} Critical`);
  if (counts.warning > 0) parts.push(`${counts.warning} Warning`);
  if (counts.normal > 0) parts.push(`${counts.normal} Normal`);
  if (counts.noReading > 0) parts.push(`${counts.noReading} no reading`);
  return parts.length === 0 ? "No patients" : parts.join(" · ");
}

export interface LongestWaiting {
  alarm: WardAlarmView;
  waitedS: number;
}

/** The unacknowledged, active critical alarm raised longest ago, and how long it has waited. Null when none. */
export function longestWaitingCritical(alarms: ReadonlyArray<WardAlarmView>, nowMs: number): LongestWaiting | null {
  let oldest: WardAlarmView | null = null;
  for (const alarm of alarms) {
    if (alarm.level !== "critical" || alarm.acknowledged || alarm.cleared_at !== null) continue;
    if (oldest === null || Date.parse(alarm.raised_at) < Date.parse(oldest.raised_at)) oldest = alarm;
  }
  if (oldest === null) return null;
  return { alarm: oldest, waitedS: Math.max(0, (nowMs - Date.parse(oldest.raised_at)) / 1000) };
}

export interface FastestRising {
  patient: WardPatient;
  pctPerMin: number;
}

/**
 * The patient whose deviation is rising fastest, by the shared rule (insights/rising.ts): the same
 * window (the last minute), the same thresholds and the same fit as the patient insight. Null when none qualifies.
 */
export function fastestRising(patients: ReadonlyArray<WardPatient>): FastestRising | null {
  let best: FastestRising | null = null;
  for (const patient of patients) {
    const series = patient.ratio_history.map((p) => ({ t: p.t, v: (p.ratio - 1) * 100 }));
    const rate = risingFit(series);
    if (!isRising(rate)) continue;
    if (best === null || rate.pctPerMin > best.pctPerMin) best = { patient, pctPerMin: rate.pctPerMin };
  }
  return best;
}

/** The patient's current deviation, for a line that names them. */
export function currentDeviation(patient: WardPatient): string {
  const pct = deviationPct(patient.pressure_drop_ratio);
  return pct === null ? "no reading" : `${pct > 0 ? "+" : ""}${Math.round(pct)}%`;
}

/** "Patient D has waited 2 min 5 s". */
export function waitingText(waiting: LongestWaiting, patientName: string): string {
  return `${patientName} has waited ${formatElapsed(waiting.waitedS * 1000)}`;
}
