/**
 * Pure rules for the patient detail view: turning stream frames into chart points, choosing the
 * metric and the time window, the KPI card numbers, and where alarms sit on the time axis. Nothing
 * here decides a status or an alarm: the backend does that. The arithmetic is only what the cards and
 * the chart need to read.
 *
 * One clock: every point carries the backend's publish time (`at`). Live frames carry it too
 * (`published_at`), so live data, history and alarms are all on the same time axis.
 */
import type { BeatPoint, SeriesPoint } from "../api/historyTypes";
import type { ComparisonStatus, StreamFrame } from "../api/types";
import type { WardAlarmView } from "../api/wardTypes";
import { deviationPct } from "../wardStatus";

/** Sample points kept in memory: 30 minutes at the 4 Hz sample rate. Older ones fall off. */
export const MAX_SERIES_POINTS = 7200;
/** Cardiac cycles kept in memory: 30 minutes at up to 2 beats a second. */
export const MAX_BEAT_POINTS = 3600;
/** The same sample spacing the backend history uses, so live and history points interleave cleanly. */
export const SERIES_SAMPLE_INTERVAL_S = 0.25;

export type MetricId = "deviation" | "pressure" | "velocity" | "flow";

export const METRICS: ReadonlyArray<{ id: MetricId; label: string; unit: string }> = [
  { id: "deviation", label: "Deviation", unit: "%" },
  { id: "pressure", label: "Pressure drop", unit: "mmHg" },
  { id: "velocity", label: "Stenosis velocity", unit: "m/s" },
  { id: "flow", label: "Flow", unit: "mL/s" },
];

export type WindowId = "1m" | "5m" | "30m" | "all";

export const WINDOWS: ReadonlyArray<{ id: WindowId; label: string; seconds: number | null }> = [
  { id: "1m", label: "1 min", seconds: 60 },
  { id: "5m", label: "5 min", seconds: 300 },
  { id: "30m", label: "30 min", seconds: 1800 },
  { id: "all", label: "All", seconds: null },
];

/** The trailing spans the KPI cards read: the current value is the mean of the last 10 s, and the trend compares it with the 20 s before. */
export const KPI_CURRENT_SPAN_S = 10;
export const KPI_TREND_SPAN_S = 30;
/** A change smaller than this fraction of the level counts as stable. */
export const TREND_STABLE_FRACTION = 0.02;

/**
 * One value a chart draws: the patient and the healthy reference at one time, and, for a cardiac
 * cycle, the min-max band around each. Sample points have no band (min equals max equals the value).
 */
export interface ChartPoint {
  t: number;
  at: string;
  status: ComparisonStatus;
  patient: number | null;
  reference: number | null;
  patientMin: number | null;
  patientMax: number | null;
  referenceMin: number | null;
  referenceMax: number | null;
}

/** A live frame as a sample point. Uses the backend publish time; falls back to `arrivalIso` for an older backend. */
export function seriesPointFromFrame(frame: StreamFrame, arrivalIso: string): SeriesPoint | null {
  const comparison = frame.comparison;
  if (!comparison) return null;
  return {
    t: frame.t,
    at: frame.published_at ?? arrivalIso,
    patient_pressure_drop_mmhg: comparison.patient_pressure_drop_mmhg,
    reference_pressure_drop_mmhg: comparison.reference_pressure_drop_mmhg,
    pressure_drop_ratio: comparison.pressure_drop_ratio,
    status: comparison.status,
    ml_flow_state: comparison.ml_flow_state,
    ml_agrees_with_status: comparison.ml_agrees_with_status ?? null,
    patient_flow_ml_s: frame.flow.proximal,
    reference_flow_ml_s: frame.reference?.flow.proximal ?? null,
    patient_velocity_m_s: frame.velocity?.stenosis_m_s ?? null,
    reference_velocity_m_s: frame.reference?.velocity.stenosis_m_s ?? null,
  };
}

/** The patient and healthy values of one metric at one sample point. `null` where the point has no value. */
export function metricPair(point: SeriesPoint, metric: MetricId): { patient: number | null; reference: number | null } {
  switch (metric) {
    case "deviation":
      return { patient: deviationPct(point.pressure_drop_ratio), reference: 0 };
    case "pressure":
      return { patient: point.patient_pressure_drop_mmhg, reference: point.reference_pressure_drop_mmhg };
    case "velocity":
      return { patient: point.patient_velocity_m_s, reference: point.reference_velocity_m_s };
    case "flow":
      return { patient: point.patient_flow_ml_s, reference: point.reference_flow_ml_s };
  }
}

/** The chart's points for a metric: deviation from the samples, the others from the cardiac-cycle beats (with bands). */
export function chartPointsFor(metric: MetricId, samples: SeriesPoint[], beats: BeatPoint[]): ChartPoint[] {
  if (metric === "deviation") {
    return samples.map((point) => {
      const pair = metricPair(point, "deviation");
      return {
        t: point.t,
        at: point.at,
        status: point.status,
        patient: pair.patient,
        reference: pair.reference,
        patientMin: pair.patient,
        patientMax: pair.patient,
        referenceMin: pair.reference,
        referenceMax: pair.reference,
      };
    });
  }
  const key = { pressure: "patient_pressure_drop_mmhg", velocity: "patient_velocity_m_s", flow: "patient_flow_ml_s" }[metric];
  const refKey = { pressure: "reference_pressure_drop_mmhg", velocity: "reference_velocity_m_s", flow: "reference_flow_ml_s" }[metric];
  return beats.map((beat) => {
    const b = beat as unknown as Record<string, number | null>;
    return {
      t: beat.t,
      at: beat.at,
      status: beat.status,
      patient: b[`${key}_mean`] ?? null,
      reference: b[`${refKey}_mean`] ?? null,
      patientMin: b[`${key}_min`] ?? null,
      patientMax: b[`${key}_max`] ?? null,
      referenceMin: b[`${refKey}_min`] ?? null,
      referenceMax: b[`${refKey}_max`] ?? null,
    };
  });
}

/** The first simulated time inside the window ending at the newest point. For "all", the oldest point. */
export function windowStartT(points: ReadonlyArray<{ t: number }>, window: WindowId): number | null {
  if (points.length === 0) return null;
  const seconds = WINDOWS.find((w) => w.id === window)?.seconds ?? null;
  return seconds === null ? points[0].t : points[points.length - 1].t - seconds;
}

/** The points inside the window. Keeps the order they were stored in. */
export function pointsInWindow<T extends { t: number }>(points: T[], window: WindowId): T[] {
  const start = windowStartT(points, window);
  if (start === null) return [];
  return points.filter((point) => point.t >= start);
}

/** Mean of a value over `[fromT, toT]`, or `null` if no point with a value falls in it. */
function meanOver(points: SeriesPoint[], fromT: number, toT: number, value: (p: SeriesPoint) => number | null): number | null {
  let sum = 0;
  let count = 0;
  for (const point of points) {
    if (point.t < fromT || point.t > toT) continue;
    const v = value(point);
    if (v === null) continue;
    sum += v;
    count += 1;
  }
  return count === 0 ? null : sum / count;
}

export type TrendDirection = "rising" | "stable" | "falling";

export interface Trend {
  direction: TrendDirection;
  /** The last-10-second mean minus the mean of the 20 seconds before it. */
  change: number;
}

export interface KpiValues {
  /** Mean patient pressure drop over the last 10 s, mmHg. */
  current: number | null;
  /** Mean healthy-reference pressure drop over the same 10 s, mmHg. */
  baseline: number | null;
  /** Patient relative to the baseline, in percent. */
  deviationPct: number | null;
  /** Direction over the last 30 s, or null until the history covers the span. */
  trend: Trend | null;
  /** The status the newest point carries, and how many seconds it has held. */
  status: ComparisonStatus | null;
  statusSeconds: number | null;
  /** Seconds since the patient's newest alarm was raised, or null when none is logged. */
  sinceLastAlarmS: number | null;
}

const pressure = (p: SeriesPoint) => p.patient_pressure_drop_mmhg;
const referencePressure = (p: SeriesPoint) => p.reference_pressure_drop_mmhg;

/** The trend of the patient's pressure drop, or null when the points do not yet span the trend window. */
export function trendOf(points: SeriesPoint[]): Trend | null {
  if (points.length < 2) return null;
  const newest = points[points.length - 1].t;
  if (newest - points[0].t < KPI_TREND_SPAN_S) return null;
  const earlier = meanOver(points, newest - KPI_TREND_SPAN_S, newest - KPI_CURRENT_SPAN_S, pressure);
  const latest = meanOver(points, newest - KPI_CURRENT_SPAN_S, newest, pressure);
  if (earlier === null || latest === null) return null;
  const change = latest - earlier;
  const level = Math.max(Math.abs(earlier), Math.abs(latest), 1e-9);
  const direction: TrendDirection =
    Math.abs(change) <= TREND_STABLE_FRACTION * level ? "stable" : change > 0 ? "rising" : "falling";
  return { direction, change };
}

export const TREND_ARROW: Record<TrendDirection, string> = { rising: "↑", stable: "→", falling: "↓" };

/** Seconds since the start of the newest run of the same status, read back from the points. */
export function statusDuration(points: SeriesPoint[]): { status: ComparisonStatus; seconds: number } | null {
  if (points.length === 0) return null;
  const last = points[points.length - 1];
  let i = points.length - 1;
  while (i > 0 && points[i - 1].status === last.status) i -= 1;
  return { status: last.status, seconds: last.t - points[i].t };
}

/** Seconds from `nowMs` back to the newest alarm raised for this patient, or null when none is logged. */
export function secondsSinceLastAlarm(alarms: WardAlarmView[], nowMs: number): number | null {
  let newest: number | null = null;
  for (const alarm of alarms) {
    const raised = Date.parse(alarm.raised_at);
    if (Number.isNaN(raised)) continue;
    if (newest === null || raised > newest) newest = raised;
  }
  return newest === null ? null : Math.max(0, (nowMs - newest) / 1000);
}

/** The KPI card values for one patient, from the points held in memory and that patient's logged alarms. */
export function computeKpis(points: SeriesPoint[], patientAlarms: WardAlarmView[], nowMs: number): KpiValues {
  const newest = points.length > 0 ? points[points.length - 1].t : null;
  const current = newest === null ? null : meanOver(points, newest - KPI_CURRENT_SPAN_S, newest, pressure);
  const baseline = newest === null ? null : meanOver(points, newest - KPI_CURRENT_SPAN_S, newest, referencePressure);
  const duration = statusDuration(points);
  return {
    current,
    baseline,
    deviationPct: current !== null && baseline !== null && baseline !== 0 ? ((current - baseline) / baseline) * 100 : null,
    trend: trendOf(points),
    status: duration?.status ?? null,
    statusSeconds: duration?.seconds ?? null,
    sinceLastAlarmS: secondsSinceLastAlarm(patientAlarms, nowMs),
  };
}

export interface AlarmMarker {
  id: string;
  /** The simulated time of the point at which the alarm was raised. */
  t: number;
  level: WardAlarmView["level"];
  cause: string;
  raised_at: string;
  resolved: boolean;
}

/**
 * Places each logged alarm on the time axis, on the backend's clock. An alarm is matched to the first
 * point published at or after it was raised. An alarm raised before the held points began is left off.
 */
export function alarmMarkers(alarms: WardAlarmView[], points: SeriesPoint[]): AlarmMarker[] {
  const markers: AlarmMarker[] = [];
  const heldFrom = points.length > 0 ? Date.parse(points[0].at) : Number.POSITIVE_INFINITY;
  for (const alarm of alarms) {
    const raised = Date.parse(alarm.raised_at);
    if (Number.isNaN(raised) || raised < heldFrom) continue;
    const point = points.find((p) => Date.parse(p.at) >= raised);
    if (point === undefined) continue;
    markers.push({
      id: alarm.id,
      t: point.t,
      level: alarm.level,
      cause: alarm.cause,
      raised_at: alarm.raised_at,
      resolved: alarm.cleared_at !== null,
    });
  }
  return markers;
}

/** `points` with `next` appended, or replaced from the start if simulated time went backwards (a new run). Capped at MAX_SERIES_POINTS. */
export function appendPoint(points: SeriesPoint[], next: SeriesPoint): SeriesPoint[] {
  const last = points[points.length - 1];
  if (last !== undefined && next.t < last.t) return [next];
  if (last !== undefined && next.t - last.t < SERIES_SAMPLE_INTERVAL_S) return points;
  const grown = [...points, next];
  return grown.length > MAX_SERIES_POINTS ? grown.slice(grown.length - MAX_SERIES_POINTS) : grown;
}

/** `beats` with `next` appended, unless that cycle is already there. Capped at MAX_BEAT_POINTS. */
export function appendBeat(beats: BeatPoint[], next: BeatPoint): BeatPoint[] {
  const last = beats[beats.length - 1];
  if (last !== undefined && next.index <= last.index) return beats;
  const grown = [...beats, next];
  return grown.length > MAX_BEAT_POINTS ? grown.slice(grown.length - MAX_BEAT_POINTS) : grown;
}

/** Joins a history response with points that arrived live while it was loading, without repeating time. */
export function mergeHistory(history: SeriesPoint[], live: SeriesPoint[]): SeriesPoint[] {
  const lastHistoryT = history.length > 0 ? history[history.length - 1].t : -Infinity;
  const fresh = live.filter((point) => point.t > lastHistoryT);
  const merged = [...history, ...fresh];
  return merged.length > MAX_SERIES_POINTS ? merged.slice(merged.length - MAX_SERIES_POINTS) : merged;
}

/** Joins history beats with live beats that arrived while it was loading, without repeating a cycle. */
export function mergeBeats(history: BeatPoint[], live: BeatPoint[]): BeatPoint[] {
  const lastIndex = history.length > 0 ? history[history.length - 1].index : -1;
  const merged = [...history, ...live.filter((beat) => beat.index > lastIndex)];
  return merged.length > MAX_BEAT_POINTS ? merged.slice(merged.length - MAX_BEAT_POINTS) : merged;
}
