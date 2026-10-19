/**
 * The one rule for "rising": the patient insight and the ward strip both call this, so they cannot disagree.
 *
 * The rule looks at the last RISING_WINDOW_S of a deviation series (percent above the healthy reference).
 * It says "rising" when the straight-line fit over that window climbs by at least RISING_PCT_PER_MIN, the
 * window spans at least RISING_MIN_SPAN_S, and the line fits the points well enough (R-squared of at least
 * STEADY_MIN_R2). The window is 60 seconds because the ward summary only carries the last minute of each
 * patient's ratio. The patient view uses the same window, so the two views agree.
 */
import { linearFit } from "./fit";

export const RISING_WINDOW_S = 60;
export const RISING_MIN_SPAN_S = 30;
export const RISING_PCT_PER_MIN = 2;
export const STEADY_MIN_R2 = 0.6;

export interface Rising {
  /** Percent per minute over the window. */
  pctPerMin: number;
  /** Share of the variation the straight line explains, 0 to 1. */
  r2: number;
  /** Time spanned by the points used. */
  spanS: number;
}

/** The fit over the newest RISING_WINDOW_S of `series` (time in seconds, value in percent), or null with too little. */
export function risingFit(series: ReadonlyArray<{ t: number; v: number }>): Rising | null {
  if (series.length === 0) return null;
  const newest = series[series.length - 1].t;
  const inWindow = series.filter((p) => newest - p.t <= RISING_WINDOW_S && Number.isFinite(p.v));
  const fit = linearFit(inWindow);
  if (fit === null || fit.spanS < RISING_MIN_SPAN_S) return null;
  return { pctPerMin: fit.slope * 60, r2: fit.r2, spanS: fit.spanS };
}

/** True when a fit meets the rule: fast enough, and steady enough. */
export function isRising(rate: Rising | null): rate is Rising {
  return rate !== null && rate.pctPerMin >= RISING_PCT_PER_MIN && rate.r2 >= STEADY_MIN_R2;
}
