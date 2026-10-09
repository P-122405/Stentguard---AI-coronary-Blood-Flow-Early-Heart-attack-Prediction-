import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { StreamFrame } from "../api/types";
import { comparisonFor } from "../testUtils/comparisonFixtures";
import { appendTracePoint, MAX_TRACE_POINTS, type SessionTrace, useSessionTrace } from "./useSessionTrace";

function frameAt(t: number, ratio: number, status: "deviating" | "significantly deviating" = "deviating"): StreamFrame {
  return {
    t,
    pressure: { proximal: 60.5, distal: 60 },
    flow: { proximal: 2, distal: 2 },
    geometry: { baseline_radius_mm: 2, effective_radius_mm: 1.5, vessel_length_mm: 40, stenosis_length_mm: 6 },
    ml_prediction: null,
    comparison: comparisonFor("B", { pressure_drop_ratio: ratio, status }),
  };
}

describe("appendTracePoint", () => {
  it("keeps the whole session within a bounded number of points", () => {
    let trace: SessionTrace = { points: [], spacingS: 0, statusChanges: [] };
    // An hour at 25 frames per second.
    for (let i = 0; i <= 90000; i++) trace = appendTracePoint(trace, { t: i * 0.04, ratio: 1 + i * 1e-5, narrowingPct: 12 });
    expect(trace.points.length).toBeLessThanOrEqual(MAX_TRACE_POINTS);
    expect(trace.points.length).toBeGreaterThan(MAX_TRACE_POINTS / 2);
    // Still spans the whole session, start to (nearly) now.
    expect(trace.points[0].t).toBe(0);
    expect(trace.points[trace.points.length - 1].t).toBeGreaterThan(3600 - 2 * trace.spacingS);
    // Points stay in time order and roughly evenly spread.
    const gaps = trace.points.slice(1).map((p, i) => p.t - trace.points[i].t);
    expect(Math.min(...gaps)).toBeGreaterThan(0);
    expect(Math.max(...gaps)).toBeLessThan(4 * (3600 / trace.points.length));
  });
});

describe("useSessionTrace", () => {
  it("records each status change once, with the old and new status and the simulated time", () => {
    const { result, rerender } = renderHook(({ frame }) => useSessionTrace("s1", frame), {
      initialProps: { frame: frameAt(0.04, 1.1) as StreamFrame | null },
    });
    rerender({ frame: frameAt(0.08, 1.2) });
    rerender({ frame: frameAt(100.4, 3.3, "significantly deviating") });
    rerender({ frame: frameAt(100.44, 3.31, "significantly deviating") });
    expect(result.current.statusChanges).toHaveLength(1);
    expect(result.current.statusChanges[0]).toMatchObject({
      t: 100.4,
      from: "deviating",
      to: "significantly deviating",
    });
    expect(result.current.points.map((p) => p.ratio)).toEqual([1.1, 1.2, 3.3, 3.31]);
  });

  it("does not treat the first status of a session as a change, and resets for a new session", () => {
    const { result, rerender } = renderHook(({ id, frame }) => useSessionTrace(id, frame), {
      initialProps: { id: "s1", frame: frameAt(0.04, 3.3, "significantly deviating") as StreamFrame | null },
    });
    expect(result.current.statusChanges).toHaveLength(0);
    act(() => rerender({ id: "s2", frame: null }));
    expect(result.current.points).toHaveLength(0);
  });
});
