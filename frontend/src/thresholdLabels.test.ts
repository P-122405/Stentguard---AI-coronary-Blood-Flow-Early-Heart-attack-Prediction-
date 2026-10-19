import { describe, expect, it } from "vitest";

import type { WardThresholds } from "./api/wardTypes";
import { criticalLabel, levelLabel, SYNTHETIC_THRESHOLD_NOTE, warningLabel } from "./thresholdLabels";

const T: WardThresholds = {
  warning_deviation_pct: 8,
  critical_deviation_pct: 225,
  warning_narrowing_pct: 10,
  critical_narrowing_pct: 50,
  clear_after_s: 10,
};

describe("threshold labels (F4)", () => {
  it("states the warning as narrowing and as the pressure-drop ratio", () => {
    expect(warningLabel(T)).toBe("Warning: ~10% narrowing (+8% pressure-drop ratio)");
  });

  it("states the critical threshold the same way", () => {
    expect(criticalLabel(T)).toBe("Critical: ~50% narrowing (+225%)");
  });

  it("picks the label for an alarm level", () => {
    expect(levelLabel("warning", T)).toBe(warningLabel(T));
    expect(levelLabel("critical", T)).toBe(criticalLabel(T));
  });

  it("carries the synthetic note", () => {
    expect(SYNTHETIC_THRESHOLD_NOTE).toBe("Synthetic thresholds, not clinically validated.");
  });
});
