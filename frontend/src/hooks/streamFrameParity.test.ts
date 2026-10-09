/**
 * Frame schema parity (monitoring redesign): `sampleStreamFrame.json` is
 * a real frame produced by the backend's own `_build_frame` (kept in sync
 * by tests/backend/test_stream_frame_schema_parity.py, which fails if its
 * key structure ever drifts from the backend's). This test proves the
 * frontend's runtime validation accepts that real frame field-for-field,
 * and rejects it when any field of the new reference/comparison blocks
 * is missing or mistyped.
 */
import { describe, expect, it } from "vitest";

import sampleFrame from "../testUtils/sampleStreamFrame.json";
import { isStreamFrame } from "./useSimulationStream";

function clone(): Record<string, unknown> {
  return JSON.parse(JSON.stringify(sampleFrame)) as Record<string, unknown>;
}

function without(path: string[]): Record<string, unknown> {
  const frame = clone();
  let target = frame as Record<string, unknown>;
  for (const key of path.slice(0, -1)) target = target[key] as Record<string, unknown>;
  delete target[path[path.length - 1]];
  return frame;
}

describe("StreamFrame parity with the real backend frame", () => {
  it("accepts the real backend frame, including reference, comparison, velocity and ml_window_index", () => {
    expect(isStreamFrame(sampleFrame)).toBe(true);
    const frame = clone();
    expect(frame.reference).not.toBeNull();
    expect(frame.comparison).not.toBeNull();
    expect((frame.reference as { label: string }).label).toBe("Healthy reference (simulated)");
  });

  it("still accepts a frame from an older backend without the additive fields", () => {
    const frame = clone();
    for (const key of ["velocity", "reference", "comparison", "ml_window_index"]) delete frame[key];
    expect(isStreamFrame(frame)).toBe(true);
  });

  const requiredPaths: string[][] = [
    ["velocity", "baseline_m_s"],
    ["velocity", "stenosis_m_s"],
    ["reference", "label"],
    ["reference", "pressure"],
    ["reference", "flow"],
    ["reference", "velocity"],
    ["reference", "geometry"],
    ["comparison", "pressure_difference_mmhg"],
    ["comparison", "pressure_difference_pct"],
    ["comparison", "flow_difference_ml_s"],
    ["comparison", "flow_difference_pct"],
    ["comparison", "patient_pressure_drop_mmhg"],
    ["comparison", "reference_pressure_drop_mmhg"],
    ["comparison", "pressure_drop_ratio"],
    ["comparison", "status"],
    ["comparison", "pressure_drop_difference_mmhg"],
    ["comparison", "stenosis_velocity_difference_m_s"],
    ["comparison", "stenosis_velocity_ratio"],
    ["comparison", "ml_agrees_with_status"],
    ["comparison", "summary"],
    ...[
      "patient_stenosis_pct",
      "reference_stenosis_pct",
      "stenosis_difference_pct_points",
      "patient_min_lumen_diameter_mm",
      "reference_min_lumen_diameter_mm",
      "min_lumen_diameter_difference_mm",
      "patient_lumen_area_mm2",
      "reference_lumen_area_mm2",
      "lumen_area_difference_mm2",
      "lumen_area_pct_of_reference",
      "patient_peak_pressure_drop_mmhg",
      "reference_peak_pressure_drop_mmhg",
      "peak_pressure_drop_difference_mmhg",
      "peak_pressure_drop_ratio",
      "patient_peak_stenosis_velocity_m_s",
      "reference_peak_stenosis_velocity_m_s",
      "peak_stenosis_velocity_difference_m_s",
      "peak_stenosis_velocity_ratio",
      "patient_resistance_pa_s_m3",
      "reference_resistance_pa_s_m3",
      "resistance_ratio",
      "within_healthy_range_max_ratio",
      "deviating_max_ratio",
    ].map((field) => ["comparison", "summary", field]),
  ];

  it.each(requiredPaths)("rejects the frame when %s.%s is missing", (...path) => {
    expect(isStreamFrame(without(path))).toBe(false);
  });

  it("rejects an unknown comparison status", () => {
    const frame = clone();
    (frame.comparison as Record<string, unknown>).status = "fine";
    expect(isStreamFrame(frame)).toBe(false);
  });

  it("accepts every documented comparison status", () => {
    for (const status of ["within healthy range", "deviating", "significantly deviating"]) {
      const frame = clone();
      (frame.comparison as Record<string, unknown>).status = status;
      expect(isStreamFrame(frame)).toBe(true);
    }
  });
});

describe("StreamFrame parity: comparison view fields", () => {
  it("accepts ml_agrees_with_status as true, false or null and rejects anything else", () => {
    for (const value of [true, false, null]) {
      const frame = clone();
      (frame.comparison as Record<string, unknown>).ml_agrees_with_status = value;
      expect(isStreamFrame(frame)).toBe(true);
    }
    const frame = clone();
    (frame.comparison as Record<string, unknown>).ml_agrees_with_status = "no";
    expect(isStreamFrame(frame)).toBe(false);
  });

  it("rejects a summary field with the wrong type", () => {
    const frame = clone();
    ((frame.comparison as Record<string, unknown>).summary as Record<string, unknown>).resistance_ratio = "4.85";
    expect(isStreamFrame(frame)).toBe(false);
  });
});

describe("StreamFrame parity: progression and trend blocks", () => {
  it("the real backend frame carries a progression and a trend block", () => {
    const comparison = clone().comparison as Record<string, Record<string, unknown>>;
    expect(comparison.progression.label).toBe("Simulated progression (time-compressed, synthetic)");
    expect(comparison.trend.direction).toBe("rising");
    expect(isStreamFrame(sampleFrame)).toBe(true);
  });

  it("accepts a frame without a progression (null) and from an older backend (absent)", () => {
    for (const value of [null, undefined]) {
      const frame = clone();
      const comparison = frame.comparison as Record<string, unknown>;
      if (value === undefined) {
        delete comparison.progression;
        delete comparison.trend;
      } else {
        comparison.progression = null;
        comparison.trend = null;
      }
      expect(isStreamFrame(frame)).toBe(true);
    }
  });

  it.each([
    "label",
    "effectiveness",
    "residual_stenosis_pct",
    "fraction_complete",
    "active",
    "start_effectiveness",
    "final_effectiveness",
    "duration_s",
    "shape",
  ])("rejects a progression block missing %s", (field) => {
    expect(isStreamFrame(without(["comparison", "progression", field]))).toBe(false);
  });

  it.each(["direction", "rate_per_s", "window_s", "next_threshold", "seconds_to_next_threshold"])(
    "rejects a trend block missing %s",
    (field) => {
      expect(isStreamFrame(without(["comparison", "trend", field]))).toBe(false);
    }
  );

  it("rejects an unknown trend direction and accepts every documented one", () => {
    for (const direction of ["rising", "stable", "falling"]) {
      const frame = clone();
      ((frame.comparison as Record<string, unknown>).trend as Record<string, unknown>).direction = direction;
      expect(isStreamFrame(frame)).toBe(true);
    }
    const frame = clone();
    ((frame.comparison as Record<string, unknown>).trend as Record<string, unknown>).direction = "up";
    expect(isStreamFrame(frame)).toBe(false);
  });
});
