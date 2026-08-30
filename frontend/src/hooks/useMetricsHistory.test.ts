/**
 * Tests for `useMetricsHistory` (Phase 6 Step 6). Mocks `getMetrics`
 * directly (matching `useSimulation.test.ts`'s own "mock at the
 * module boundary" convention) -- no real network call.
 */
import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as apiClient from "../api/client";
import type { SessionMetrics, StreamFrame } from "../api/types";
import { MAX_HISTORY_POINTS, useMetricsHistory } from "./useMetricsHistory";

vi.mock("../api/client", async () => {
  const actual = await vi.importActual<typeof import("../api/client")>("../api/client");
  return { ...actual, getMetrics: vi.fn() };
});

const getMetricsMock = vi.mocked(apiClient.getMetrics);

function makeFrame(t: number): StreamFrame {
  return {
    t,
    pressure: { proximal: 100 + t, distal: 90 },
    flow: { proximal: 4, distal: 4 },
    geometry: { baseline_radius_mm: 2, effective_radius_mm: 1, vessel_length_mm: 40, stenosis_length_mm: 6 },
    ml_prediction: null,
  };
}

function makeMetrics(sessionId: string): SessionMetrics {
  return {
    session_id: sessionId,
    scenario_id: "severe",
    status: "running",
    mean_flow: 4,
    peak_flow: 5,
    min_flow: 3,
    mean_pressure: 110,
    min_pressure: 95,
    max_pressure: 120,
    mean_velocity_baseline: 0.5,
    peak_velocity_baseline: 0.8,
    mean_velocity_stenosis: 1.2,
    peak_velocity_stenosis: 2.0,
    mean_pressure_drop: 15,
    max_pressure_drop: 20,
    mean_pressure_drop_baseline: 5,
    mean_pressure_drop_stenosis_extra: 10,
    stenosis_percentage: 80,
    resistance_total_pa_s_m3: 123.4,
    units: { time: "s", flow: "mL/s", pressure: "mmHg", pressure_drop: "mmHg", velocity: "m/s" },
  };
}

describe("useMetricsHistory", () => {
  beforeEach(() => {
    getMetricsMock.mockReset();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("starts idle: empty history, no metrics, no fetch", () => {
    const { result } = renderHook(({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
      useMetricsHistory(sessionId, frame), { initialProps: { sessionId: null, frame: null } }
    );

    expect(result.current.history).toEqual([]);
    expect(result.current.metrics).toBeNull();
    expect(result.current.metricsError).toBeNull();
    expect(getMetricsMock).not.toHaveBeenCalled();
  });

  it("the first received frame creates chart history", () => {
    getMetricsMock.mockResolvedValue({ ok: true, data: makeMetrics("s1") });
    const { result, rerender } = renderHook(
      ({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
        useMetricsHistory(sessionId, frame),
      { initialProps: { sessionId: "s1", frame: null as StreamFrame | null } }
    );

    const frame1 = makeFrame(1);
    rerender({ sessionId: "s1", frame: frame1 });

    expect(result.current.history).toEqual([frame1]);
  });

  it("subsequent frames append in order", () => {
    getMetricsMock.mockResolvedValue({ ok: true, data: makeMetrics("s1") });
    const frame1 = makeFrame(1);
    const frame2 = makeFrame(2);
    const { result, rerender } = renderHook(
      ({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
        useMetricsHistory(sessionId, frame),
      { initialProps: { sessionId: "s1", frame: frame1 as StreamFrame | null } }
    );

    rerender({ sessionId: "s1", frame: frame2 });

    expect(result.current.history).toEqual([frame1, frame2]);
  });

  it("does not fabricate a point when the same frame reference recurs (pause)", () => {
    getMetricsMock.mockResolvedValue({ ok: true, data: makeMetrics("s1") });
    const frame1 = makeFrame(1);
    const { result, rerender } = renderHook(
      ({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
        useMetricsHistory(sessionId, frame),
      { initialProps: { sessionId: "s1", frame: frame1 as StreamFrame | null } }
    );

    // Simulates a paused stream: no new frame arrives, so the same
    // reference is passed again on re-render.
    rerender({ sessionId: "s1", frame: frame1 });
    rerender({ sessionId: "s1", frame: frame1 });

    expect(result.current.history).toEqual([frame1]);
  });

  it("resume continues appending from the next new frame", () => {
    getMetricsMock.mockResolvedValue({ ok: true, data: makeMetrics("s1") });
    const frame1 = makeFrame(1);
    const frame2 = makeFrame(2);
    const { result, rerender } = renderHook(
      ({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
        useMetricsHistory(sessionId, frame),
      { initialProps: { sessionId: "s1", frame: frame1 as StreamFrame | null } }
    );

    rerender({ sessionId: "s1", frame: frame1 }); // paused, no change
    rerender({ sessionId: "s1", frame: frame2 }); // resumed, new frame

    expect(result.current.history).toEqual([frame1, frame2]);
  });

  it("stop/completion (sessionId -> null) preserves the accumulated history and metrics", () => {
    getMetricsMock.mockResolvedValue({ ok: true, data: makeMetrics("s1") });
    const frame1 = makeFrame(1);
    const { result, rerender } = renderHook(
      ({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
        useMetricsHistory(sessionId, frame),
      { initialProps: { sessionId: "s1" as string | null, frame: frame1 as StreamFrame | null } }
    );

    rerender({ sessionId: null, frame: frame1 }); // useSimulation() clears sessionId on stop/close

    expect(result.current.history).toEqual([frame1]);
  });

  it("starting a new, distinct session clears the previous session's history and metrics", async () => {
    getMetricsMock.mockResolvedValueOnce({ ok: true, data: makeMetrics("s1") });
    const frame1 = makeFrame(1);
    const { result, rerender } = renderHook(
      ({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
        useMetricsHistory(sessionId, frame),
      { initialProps: { sessionId: "s1" as string | null, frame: frame1 as StreamFrame | null } }
    );
    await waitFor(() => expect(result.current.metrics?.session_id).toBe("s1"));

    rerender({ sessionId: null, frame: frame1 }); // session 1 ends

    getMetricsMock.mockResolvedValueOnce({ ok: true, data: makeMetrics("s2") });
    rerender({ sessionId: "s2", frame: frame1 }); // session 2 starts

    expect(result.current.history).toEqual([]);
    expect(result.current.metrics).toBeNull();
    await waitFor(() => expect(result.current.metrics?.session_id).toBe("s2"));
  });

  it("fetches GET /metrics/{session_id} exactly once per session, not once per frame", async () => {
    getMetricsMock.mockResolvedValue({ ok: true, data: makeMetrics("s1") });
    const { rerender } = renderHook(
      ({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
        useMetricsHistory(sessionId, frame),
      { initialProps: { sessionId: "s1", frame: null as StreamFrame | null } }
    );

    for (let i = 1; i <= 5; i++) {
      rerender({ sessionId: "s1", frame: makeFrame(i) });
    }
    await waitFor(() => expect(getMetricsMock).toHaveBeenCalledTimes(1));
    expect(getMetricsMock).toHaveBeenCalledWith("s1");
  });

  it("surfaces a sanitized error when the metrics fetch fails, without touching history", async () => {
    getMetricsMock.mockResolvedValue({ ok: false, error: { kind: "http", message: "unknown session id: 's1'", status: 404 } });
    const frame1 = makeFrame(1);
    const { result } = renderHook(
      ({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
        useMetricsHistory(sessionId, frame),
      { initialProps: { sessionId: "s1", frame: frame1 as StreamFrame | null } }
    );

    await waitFor(() => expect(result.current.metricsError).toBe("unknown session id: 's1'"));
    expect(result.current.metrics).toBeNull();
    expect(result.current.history).toEqual([frame1]);
  });

  it("caps history at MAX_HISTORY_POINTS, dropping the oldest points first", () => {
    getMetricsMock.mockResolvedValue({ ok: true, data: makeMetrics("s1") });
    const { result, rerender } = renderHook(
      ({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
        useMetricsHistory(sessionId, frame),
      { initialProps: { sessionId: "s1", frame: null as StreamFrame | null } }
    );

    const total = MAX_HISTORY_POINTS + 50;
    for (let i = 1; i <= total; i++) {
      rerender({ sessionId: "s1", frame: makeFrame(i) });
    }

    expect(result.current.history).toHaveLength(MAX_HISTORY_POINTS);
    expect(result.current.history[0].t).toBe(total - MAX_HISTORY_POINTS + 1);
    expect(result.current.history[result.current.history.length - 1].t).toBe(total);
  });

  it("never produces chart data when no frame has ever arrived, even with an active session id", () => {
    getMetricsMock.mockResolvedValue({ ok: true, data: makeMetrics("s1") });
    const { result } = renderHook(
      ({ sessionId, frame }: { sessionId: string | null; frame: StreamFrame | null }) =>
        useMetricsHistory(sessionId, frame),
      { initialProps: { sessionId: "s1", frame: null as StreamFrame | null } }
    );

    expect(result.current.history).toEqual([]);
  });
});
