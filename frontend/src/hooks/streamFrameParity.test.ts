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
