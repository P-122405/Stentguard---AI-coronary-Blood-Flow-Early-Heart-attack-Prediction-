/**
 * Display rules for one ward patient's card: which badge it gets, the deviation from the
 * healthy reference as a signed percentage, and the sparkline geometry.
 *
 * The status is decided by the backend (backend/app/services/comparison.py) and only
 * mapped to a badge here. The deviation is the same pressure-drop ratio the backend
 * compares against the healthy reference, written as a percentage above it.
 */

export type WardBadge = "normal" | "warning" | "critical" | "no-reading";

export const BADGE_LABEL: Record<WardBadge, string> = {
  normal: "Normal",
  warning: "Warning",
  critical: "Critical",
  "no-reading": "No reading",
};

export function badgeFor(status: string | null): WardBadge {
  if (status === "within healthy range") return "normal";
  if (status === "deviating") return "warning";
  if (status === "significantly deviating") return "critical";
  return "no-reading";
}

/** Percent above the healthy reference's pressure drop: a ratio of 1.25 is 25. Null without a reading. */
export function deviationPct(ratio: number | null): number | null {
  return ratio === null ? null : (ratio - 1) * 100;
}

/** A signed whole percent such as "+25%", "-2%" or "0%". "--" when there is no reading. */
export function formatDeviation(pct: number | null): string {
  if (pct === null) return "--";
  const rounded = Math.round(pct);
  return `${rounded > 0 ? "+" : ""}${rounded}%`;
}

export interface SparklineGeometry {
  /** SVG `points` for a 100 x 24 viewBox. */
  line: string;
  /** Y position of the healthy baseline (0%). */
  baselineY: number;
}

/**
 * Plots the values on a 100 x 24 viewBox. The scale always includes 0, so the healthy
 * baseline is on screen even when every value is above it or below it.
 */
export function sparklineGeometry(values: number[]): SparklineGeometry | null {
  if (values.length < 2) return null;
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const span = high - low || 1;
  const y = (value: number) => 22 - ((value - low) / span) * 20;
  const line = values
    .map((value, i) => `${((i / (values.length - 1)) * 100).toFixed(2)},${y(value).toFixed(2)}`)
    .join(" ");
  return { line, baselineY: y(0) };
}
