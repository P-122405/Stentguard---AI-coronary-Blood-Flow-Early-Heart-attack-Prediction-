/**
 * Insights for one patient, from the points held for their detail view and their logged alarms.
 *
 * Pure and deterministic: no model, no language generation. Each rule is a small function that either
 * returns one plain-English line (when it is true for this data) or null. Only true lines are shown, and
 * they are ranked by urgency. The numbers in the summary (time in status, counts, peak, agreement) are
 * arithmetic on the same points and alarms.
 *
 * Nothing here decides a status or an alarm. The backend does that; this only reads what it sent.
 */
import type { SeriesPoint } from "../api/historyTypes";
import type { WardAlarmView } from "../api/wardTypes";
import { formatElapsed } from "../alarms/alarmRules";
import { badgeFor, deviationPct } from "../wardStatus";
import { linearFit } from "./fit";

/** A gap between two points longer than this is a pause in the stream, not time in a status. */
export const MAX_GAP_S = 5;
/** The spacing of the newest sample, used for the last point's share of time. */
const LAST_POINT_S = 0.25;

/** Rising-deviation rule: how far back to look, how steep counts as rising, and how straight the rise must be. */
export const RISING_WINDOW_S = 600;
export const RISING_MIN_SPAN_S = 60;
export const RISING_PCT_PER_MIN = 2;
export const STEADY_MIN_R2 = 0.6;

/** The ML-disagreement rule: how many comparable points before it speaks, and how often disagreement must occur. */
export const ML_MIN_COMPARABLE = 40;
export const ML_DISAGREE_PCT = 25;

export type StatusBucket = "normal" | "warning" | "critical";

export interface StatusSeconds {
  normal: number;
  warning: number;
  critical: number;
  /** The sum of the three. */
  total: number;
}

/**
 * Seconds spent in each status over the points. Each point owns the time up to the next point, capped at
 * MAX_GAP_S so a paused stream is not counted as time in a status. The last point owns one sample spacing.
 */
export function timeInStatus(points: ReadonlyArray<SeriesPoint>): StatusSeconds {
  const out: StatusSeconds = { normal: 0, warning: 0, critical: 0, total: 0 };
  for (let i = 0; i < points.length; i += 1) {
    const next = points[i + 1];
    const span = next === undefined ? LAST_POINT_S : Math.min(next.t - points[i].t, MAX_GAP_S);
    const bucket = badgeFor(points[i].status);
    if (!(span > 0) || bucket === "no-reading") continue;
    out[bucket as StatusBucket] += span;
    out.total += span;
  }
  return out;
}

export interface AlarmCounts {
  warnings: number;
  criticals: number;
  acknowledged: number;
  doctorNotified: number;
  /** Warnings plus criticals: each log entry is one alarm raised. */
  total: number;
}

/** How many alarms this run raised, and how many were acknowledged or passed to a doctor. */
export function alarmCounts(alarms: ReadonlyArray<WardAlarmView>): AlarmCounts {
  let warnings = 0;
  let criticals = 0;
  let acknowledged = 0;
  let doctorNotified = 0;
  for (const alarm of alarms) {
    if (alarm.level === "warning") warnings += 1;
    else criticals += 1;
    if (alarm.acknowledged) acknowledged += 1;
    if (alarm.doctor_notified_at !== null) doctorNotified += 1;
  }
  return { warnings, criticals, acknowledged, doctorNotified, total: alarms.length };
}

export interface PeakDeviation {
  /** Largest deviation from the healthy reference over the points, in percent. */
  pct: number;
  /** The simulated time of that peak. */
  t: number;
  /** The backend publish time of that peak. */
  at: string;
}

/** The largest deviation over the points, or null with none. */
export function peakDeviation(points: ReadonlyArray<SeriesPoint>): PeakDeviation | null {
  let best: PeakDeviation | null = null;
  for (const point of points) {
    const pct = deviationPct(point.pressure_drop_ratio);
    if (pct === null) continue;
    if (best === null || pct > best.pct) best = { pct, t: point.t, at: point.at };
  }
  return best;
}

export interface MlAgreement {
  /** Points where the backend could compare the ML class with the physics status. */
  comparable: number;
  agree: number;
  /** Share of comparable points where the two agree, 0 to 100; null with none to compare. */
  agreePct: number | null;
  /** Share of comparable points where they disagree, 0 to 100; null with none to compare. */
  disagreePct: number | null;
}

/** How often the ML class and the physics status fell in the same band, over the points that could be compared. */
export function mlAgreement(points: ReadonlyArray<SeriesPoint>): MlAgreement {
  let comparable = 0;
  let agree = 0;
  for (const point of points) {
    if (point.ml_agrees_with_status === null) continue;
    comparable += 1;
    if (point.ml_agrees_with_status) agree += 1;
  }
  if (comparable === 0) return { comparable, agree, agreePct: null, disagreePct: null };
  const agreePct = (agree / comparable) * 100;
  return { comparable, agree, agreePct, disagreePct: 100 - agreePct };
}

/** How the deviation has been moving over the last few minutes: percent per minute, and how straight it is. */
export function deviationTrend(points: ReadonlyArray<SeriesPoint>): { pctPerMin: number; r2: number; spanS: number } | null {
  if (points.length === 0) return null;
  const newest = points[points.length - 1].t;
  const series: Array<{ t: number; v: number }> = [];
  for (const point of points) {
    if (newest - point.t > RISING_WINDOW_S) continue;
    const v = deviationPct(point.pressure_drop_ratio);
    if (v !== null) series.push({ t: point.t, v });
  }
  const fit = linearFit(series);
  if (fit === null) return null;
  return { pctPerMin: fit.slope * 60, r2: fit.r2, spanS: fit.spanS };
}

/** One insight line: what it says, and how urgent it is (higher first). */
export interface Insight {
  id: "critical-now" | "doctor-not-notified" | "rising" | "unacknowledged" | "ml-disagreement" | "peak" | "recovered";
  urgency: number;
  text: string;
}

export interface PatientInsightInput {
  points: ReadonlyArray<SeriesPoint>;
  alarms: ReadonlyArray<WardAlarmView>;
  /** The current time, in ms: the same clock the alarms use. */
  nowMs: number;
  warningDeviationPct: number;
}

function duration(seconds: number): string {
  return formatElapsed(seconds * 1000);
}

function activeCritical(alarms: ReadonlyArray<WardAlarmView>): WardAlarmView | null {
  return alarms.find((a) => a.level === "critical" && a.cleared_at === null) ?? null;
}

/** "Critical for 4 min 20 s, unacknowledged for 1 min": true while the newest point is critical. */
export function ruleCriticalNow(input: PatientInsightInput): Insight | null {
  const last = input.points[input.points.length - 1];
  if (!last || badgeFor(last.status) !== "critical") return null;
  let run = 0;
  for (let i = input.points.length - 1; i >= 0 && badgeFor(input.points[i].status) === "critical"; i -= 1) {
    run = last.t - input.points[i].t;
  }
  const active = activeCritical(input.alarms);
  let text = `Critical for ${duration(run)}`;
  let urgency = 85;
  if (active && !active.acknowledged) {
    const waited = Math.max(0, (input.nowMs - Date.parse(active.raised_at)) / 1000);
    text += `, unacknowledged for ${duration(waited)}`;
    urgency = 100;
  } else if (active && active.acknowledged) {
    text += ", acknowledged";
  }
  return { id: "critical-now", urgency, text };
}

/** True while a critical alarm is active and no doctor has been notified about it. */
export function ruleDoctorNotPaged(input: PatientInsightInput): Insight | null {
  const active = activeCritical(input.alarms);
  if (!active || active.doctor_notified_at !== null) return null;
  return { id: "doctor-not-notified", urgency: 95, text: "No doctor has been notified about the active critical alarm" };
}

/** "Deviation rising steadily over the last 10 min (+X%/min)": a fast, straight rise over at least a minute. */
export function ruleRisingDeviation(input: PatientInsightInput): Insight | null {
  const trend = deviationTrend(input.points);
  if (trend === null || trend.spanS < RISING_MIN_SPAN_S) return null;
  if (trend.pctPerMin < RISING_PCT_PER_MIN || trend.r2 < STEADY_MIN_R2) return null;
  const minutes = Math.max(1, Math.round(Math.min(trend.spanS, RISING_WINDOW_S) / 60));
  return {
    id: "rising",
    urgency: 70,
    text: `Deviation rising steadily over the last ${minutes} min (+${trend.pctPerMin.toFixed(1)}%/min)`,
  };
}

/** "ML assessment disagrees with physics 35% of the time - review recommended". */
export function ruleMlDisagreement(input: PatientInsightInput): Insight | null {
  const agreement = mlAgreement(input.points);
  if (agreement.comparable < ML_MIN_COMPARABLE || agreement.disagreePct === null) return null;
  if (agreement.disagreePct < ML_DISAGREE_PCT) return null;
  return {
    id: "ml-disagreement",
    urgency: 50,
    text: `ML assessment disagrees with physics ${Math.round(agreement.disagreePct)}% of the time, review recommended`,
  };
}

/** "2 alarms still unacknowledged": only when the patient is not critical now (that case has its own line). */
export function ruleUnacknowledged(input: PatientInsightInput): Insight | null {
  const last = input.points[input.points.length - 1];
  if (last && badgeFor(last.status) === "critical") return null;
  const open = input.alarms.filter((a) => !a.acknowledged && a.cleared_at === null).length;
  if (open === 0) return null;
  return {
    id: "unacknowledged",
    urgency: 60,
    text: open === 1 ? "1 alarm still unacknowledged" : `${open} alarms still unacknowledged`,
  };
}

/** "Peak deviation +X% at MM:SS": only when the peak reached the warning threshold. */
export function rulePeakDeviation(input: PatientInsightInput): Insight | null {
  const peak = peakDeviation(input.points);
  if (peak === null || peak.pct < input.warningDeviationPct) return null;
  return {
    id: "peak",
    urgency: 30,
    text: `Peak deviation +${Math.round(peak.pct)}% at ${duration(peak.t)}`,
  };
}

/** "Back within the healthy range for X": the newest point is normal and an earlier alarm has resolved. */
export function ruleRecovered(input: PatientInsightInput): Insight | null {
  const last = input.points[input.points.length - 1];
  if (!last || badgeFor(last.status) !== "normal") return null;
  if (!input.alarms.some((a) => a.cleared_at !== null)) return null;
  let run = 0;
  for (let i = input.points.length - 1; i >= 0 && badgeFor(input.points[i].status) === "normal"; i -= 1) {
    run = last.t - input.points[i].t;
  }
  return { id: "recovered", urgency: 20, text: `Back within the healthy range for ${duration(run)}` };
}

const RULES: Array<(input: PatientInsightInput) => Insight | null> = [
  ruleCriticalNow,
  ruleDoctorNotPaged,
  ruleRisingDeviation,
  ruleUnacknowledged,
  ruleMlDisagreement,
  rulePeakDeviation,
  ruleRecovered,
];

/** The true insight lines for this patient, most urgent first, at most `limit` of them. */
export function buildPatientInsights(input: PatientInsightInput, limit = 3): Insight[] {
  const lines: Insight[] = [];
  for (const rule of RULES) {
    const line = rule(input);
    if (line !== null) lines.push(line);
  }
  return lines.sort((a, b) => b.urgency - a.urgency).slice(0, limit);
}
