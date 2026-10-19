/**
 * The words the UI uses for the two alarm thresholds. The numbers come from the ward summary (which
 * reads config/alarm_thresholds.json); the narrowing figures are the simulator's synthetic severity
 * bounds, shown as a plain-language equivalent. None of this is a clinical threshold.
 */
import type { WardThresholds } from "./api/wardTypes";

export const SYNTHETIC_THRESHOLD_NOTE = "Synthetic thresholds, not clinically validated.";

export function warningLabel(t: WardThresholds): string {
  return `Warning: ~${t.warning_narrowing_pct}% narrowing (+${t.warning_deviation_pct}% pressure-drop ratio)`;
}

export function criticalLabel(t: WardThresholds): string {
  return `Critical: ~${t.critical_narrowing_pct}% narrowing (+${t.critical_deviation_pct}%)`;
}

/** The label for the level of an alarm, for tooltips and titles. */
export function levelLabel(level: "warning" | "critical", t: WardThresholds): string {
  return level === "critical" ? criticalLabel(t) : warningLabel(t);
}
