import { describe, expect, it } from "vitest";

import type { SeriesPoint } from "../api/historyTypes";
import type { StreamFrame } from "../api/types";
import type { WardAlarmView } from "../api/wardTypes";
import type { BeatPoint } from "../api/historyTypes";
import {
  MAX_BEAT_POINTS,
  MAX_SERIES_POINTS,
  alarmMarkers,
  appendBeat,
  appendPoint,
  chartPointsFor,
  computeKpis,
  mergeBeats,
  mergeHistory,
  metricPair,
  pointsInWindow,
  seriesPointFromFrame,
  statusDuration,
  trendOf,
  windowStartT,
} from "./series";

/** A point with a patient and reference pressure drop, and the given status. Wall time is `at`. */
function point(t: number, patientDrop: number, referenceDrop = 12, status: SeriesPoint["status"] = "deviating", at?: string): SeriesPoint {
  return {
    t,
    at: at ?? new Date(Date.parse("2026-10-16T10:00:00Z") + t * 1000).toISOString(),
    patient_pressure_drop_mmhg: patientDrop,
    reference_pressure_drop_mmhg: referenceDrop,
    pressure_drop_ratio: patientDrop / referenceDrop,
    status,
    ml_flow_state: "mild",
    ml_agrees_with_status: null,
    patient_flow_ml_s: 2,
    reference_flow_ml_s: 2,
    patient_velocity_m_s: 0.4,
    reference_velocity_m_s: 0.2,
  };
}

function alarm(overrides: Partial<WardAlarmView> = {}): WardAlarmView {
  return {
    id: "a1",
    patient_id: "p-d",
    patient_name: "Patient D",
    level: "critical",
    raised_at: "2026-10-16T10:00:05Z",
    cause: "Significantly deviating",
    metric: "Pressure drop vs healthy reference",
    value_pct: 300,
    acknowledged: false,
    acknowledged_at: null,
    doctor_notified_at: null,
    cleared_at: null,
    clear_reason: null,
    ...overrides,
  };
}

describe("seriesPointFromFrame", () => {
  it("copies the frame's own values into a point, with the arrival time", () => {
    const frame = {
      t: 4.5,
      flow: { proximal: 2.5, distal: 2.5 },
      velocity: { baseline_m_s: 0.1, stenosis_m_s: 0.6 },
      reference: {
        label: "Healthy reference (simulated)",
        flow: { proximal: 2.4, distal: 2.4 },
        velocity: { baseline_m_s: 0.1, stenosis_m_s: 0.3 },
      },
      comparison: {
        patient_pressure_drop_mmhg: 20,
        reference_pressure_drop_mmhg: 10,
        pressure_drop_ratio: 2,
        ml_flow_state: "mild",
        status: "deviating",
      },
    } as unknown as StreamFrame;
    const built = seriesPointFromFrame(frame, "2026-10-16T10:00:04Z");
    expect(built).toMatchObject({
      t: 4.5,
      at: "2026-10-16T10:00:04Z",
      patient_pressure_drop_mmhg: 20,
      reference_pressure_drop_mmhg: 10,
      pressure_drop_ratio: 2,
      status: "deviating",
      patient_flow_ml_s: 2.5,
      reference_flow_ml_s: 2.4,
      patient_velocity_m_s: 0.6,
      reference_velocity_m_s: 0.3,
    });
  });

  it("returns null for a frame without a comparison", () => {
    expect(seriesPointFromFrame({ t: 1, flow: { proximal: 1 } } as unknown as StreamFrame, "x")).toBeNull();
  });
});

describe("metricPair", () => {
  it("reads deviation as a percentage above the healthy reference", () => {
    expect(metricPair(point(1, 24, 12), "deviation")).toEqual({ patient: 100, reference: 0 });
  });

  it("reads the other metrics straight from the point", () => {
    expect(metricPair(point(1, 24, 12), "pressure")).toEqual({ patient: 24, reference: 12 });
    expect(metricPair(point(1, 24, 12), "velocity")).toEqual({ patient: 0.4, reference: 0.2 });
    expect(metricPair(point(1, 24, 12), "flow")).toEqual({ patient: 2, reference: 2 });
  });
});

describe("time windows", () => {
  const points = [point(0, 12), point(30, 12), point(60, 12), point(120, 12), point(300, 12)];

  it("takes the window ending at the newest point", () => {
    expect(windowStartT(points, "1m")).toBe(240);
    expect(pointsInWindow(points, "1m").map((p) => p.t)).toEqual([300]);
    expect(pointsInWindow(points, "5m").map((p) => p.t)).toEqual([0, 30, 60, 120, 300]);
  });

  it("'all' starts at the oldest point", () => {
    expect(windowStartT(points, "all")).toBe(0);
    expect(pointsInWindow(points, "all")).toHaveLength(5);
  });

  it("is empty with no points", () => {
    expect(pointsInWindow([], "5m")).toEqual([]);
  });
});

describe("trendOf", () => {
  it("is null until the history covers the 30 s trend window", () => {
    expect(trendOf([point(0, 12), point(10, 20)])).toBeNull();
  });

  it("reports a rising pressure drop", () => {
    const points = Array.from({ length: 41 }, (_, i) => point(i, 12 + i * 0.5));
    const trend = trendOf(points);
    expect(trend?.direction).toBe("rising");
    expect(trend?.change).toBeGreaterThan(0);
  });

  it("reports a falling pressure drop", () => {
    const points = Array.from({ length: 41 }, (_, i) => point(i, 40 - i * 0.5));
    expect(trendOf(points)?.direction).toBe("falling");
  });

  it("reports stable when the change is under 2% of the level", () => {
    const points = Array.from({ length: 41 }, (_, i) => point(i, 20 + (i % 2) * 0.01));
    expect(trendOf(points)?.direction).toBe("stable");
  });
});

describe("statusDuration", () => {
  it("counts back to the start of the newest run of one status", () => {
    const points = [
      point(0, 12, 12, "within healthy range"),
      point(5, 30, 12, "deviating"),
      point(10, 40, 12, "deviating"),
      point(20, 60, 12, "significantly deviating"),
      point(30, 61, 12, "significantly deviating"),
    ];
    expect(statusDuration(points)).toEqual({ status: "significantly deviating", seconds: 10 });
  });

  it("is null with no points", () => {
    expect(statusDuration([])).toBeNull();
  });
});

describe("computeKpis", () => {
  it("gives the mean of the last 10 s against the healthy baseline, and the deviation", () => {
    const points = Array.from({ length: 41 }, (_, i) => point(i, 24, 12));
    const kpis = computeKpis(points, [], Date.parse("2026-10-16T10:00:40Z"));
    expect(kpis.current).toBeCloseTo(24);
    expect(kpis.baseline).toBeCloseTo(12);
    expect(kpis.deviationPct).toBeCloseTo(100);
    expect(kpis.status).toBe("deviating");
    expect(kpis.statusSeconds).toBe(40);
  });

  it("reports the time since the newest alarm, or none", () => {
    const now = Date.parse("2026-10-16T10:01:05Z");
    expect(computeKpis([point(0, 12)], [], now).sinceLastAlarmS).toBeNull();
    const older = alarm({ id: "old", raised_at: "2026-10-16T10:00:05Z" });
    const newer = alarm({ id: "new", raised_at: "2026-10-16T10:01:00Z" });
    expect(computeKpis([point(0, 12)], [older, newer], now).sinceLastAlarmS).toBe(5);
  });

  it("has no current value or deviation before any point arrives", () => {
    const kpis = computeKpis([], [], Date.now());
    expect(kpis.current).toBeNull();
    expect(kpis.deviationPct).toBeNull();
    expect(kpis.status).toBeNull();
  });
});

describe("alarmMarkers", () => {
  it("places an alarm at the first point published at or after it was raised", () => {
    const points = [
      point(0, 12, 12, "within healthy range", "2026-10-16T10:00:00Z"),
      point(5, 30, 12, "deviating", "2026-10-16T10:00:05Z"),
      point(6, 60, 12, "significantly deviating", "2026-10-16T10:00:06Z"),
    ];
    const markers = alarmMarkers([alarm({ raised_at: "2026-10-16T10:00:05.100Z" })], points);
    expect(markers).toHaveLength(1);
    expect(markers[0]).toMatchObject({ t: 6, level: "critical", resolved: false });
  });

  it("leaves off an alarm raised before the held points began, and marks resolved ones", () => {
    const points = [
      point(0, 12, 12, "within healthy range", "2026-10-16T10:00:10Z"),
      point(5, 12, 12, "within healthy range", "2026-10-16T10:00:15Z"),
    ];
    const early = alarm({ id: "early", raised_at: "2026-10-16T10:00:00Z" });
    const resolved = alarm({ id: "r", raised_at: "2026-10-16T10:00:12Z", cleared_at: "2026-10-16T10:00:30Z" });
    const markers = alarmMarkers([early, resolved], points);
    expect(markers.map((m) => m.id)).toEqual(["r"]);
    expect(markers[0].resolved).toBe(true);
  });
});

describe("appending and merging", () => {
  it("skips a point that falls between samples", () => {
    const points = [point(0, 12)];
    expect(appendPoint(points, point(0.1, 13))).toBe(points);
    expect(appendPoint(points, point(0.25, 13))).toHaveLength(2);
  });

  it("starts again when simulated time goes back (a new run)", () => {
    expect(appendPoint([point(50, 12), point(51, 12)], point(0, 12))).toEqual([expect.objectContaining({ t: 0 })]);
  });

  it("caps the points in memory, dropping the oldest", () => {
    let points: SeriesPoint[] = [];
    for (let k = 0; k < MAX_SERIES_POINTS + 20; k += 1) points = appendPoint(points, point(k * 0.25, 12));
    expect(points).toHaveLength(MAX_SERIES_POINTS);
    expect(points[0].t).toBe(20 * 0.25);
  });

  it("joins history with live points that came in while it loaded, without repeating time", () => {
    const history = [point(0, 12), point(0.25, 12)];
    const live = [point(0.25, 12), point(0.5, 13)];
    expect(mergeHistory(history, live).map((p) => p.t)).toEqual([0, 0.25, 0.5]);
  });
});

/** A cardiac-cycle beat with the given index and pressure-drop mean, min and max. */
function beat(index: number, mean: number, min: number, max: number): BeatPoint {
  const keys = {
    index,
    t: index + 0.5,
    at: new Date(Date.parse("2026-10-16T10:00:00Z") + index * 1000).toISOString(),
    period_s: 1,
    sample_count: 10,
    status: "deviating",
    pressure_drop_ratio_mean: mean / 12,
    patient_pressure_drop_mmhg_mean: mean,
    patient_pressure_drop_mmhg_min: min,
    patient_pressure_drop_mmhg_max: max,
    reference_pressure_drop_mmhg_mean: 12,
    reference_pressure_drop_mmhg_min: 12,
    reference_pressure_drop_mmhg_max: 12,
  };
  const full: Record<string, unknown> = { ...keys };
  for (const q of ["patient_flow_ml_s", "reference_flow_ml_s", "patient_velocity_m_s", "reference_velocity_m_s"]) {
    for (const agg of ["mean", "min", "max"]) full[q + "_" + agg] = null;
  }
  return full as unknown as BeatPoint;
}

describe("one clock (F3)", () => {
  it("uses the backend publish time on a live point when the frame carries it", () => {
    const frame = {
      t: 1,
      published_at: "2026-10-16T10:00:09.500000+00:00",
      flow: { proximal: 2 },
      comparison: { patient_pressure_drop_mmhg: 12, reference_pressure_drop_mmhg: 12, pressure_drop_ratio: 1, status: "within healthy range", ml_flow_state: null, ml_agrees_with_status: null },
    } as unknown as StreamFrame;
    expect(seriesPointFromFrame(frame, "2026-10-16T10:00:20Z")?.at).toBe("2026-10-16T10:00:09.500000+00:00");
  });
});

describe("chart points (F1)", () => {
  it("draws pressure from the cardiac-cycle beats, with their min and max band", () => {
    const pts = chartPointsFor("pressure", [], [beat(0, 20, 18, 22)]);
    expect(pts).toEqual([
      expect.objectContaining({ t: 0.5, patient: 20, patientMin: 18, patientMax: 22, reference: 12, referenceMin: 12, referenceMax: 12 }),
    ]);
  });

  it("draws deviation from the samples, with no band", () => {
    const samples = [point(0, 24), point(0.25, 30)];
    const pts = chartPointsFor("deviation", samples, []);
    expect(pts[1]).toMatchObject({ t: 0.25, patient: 150, reference: 0, patientMin: 150, patientMax: 150 });
  });
});

describe("beats", () => {
  it("appends a new cycle once, and ignores one already held", () => {
    const beats = appendBeat([beat(0, 20, 18, 22)], beat(1, 21, 19, 23));
    expect(beats.map((b) => b.index)).toEqual([0, 1]);
    expect(appendBeat(beats, beat(1, 21, 19, 23))).toBe(beats);
  });

  it("caps the beats in memory, dropping the oldest", () => {
    let beats: BeatPoint[] = [];
    for (let k = 0; k < MAX_BEAT_POINTS + 5; k += 1) beats = appendBeat(beats, beat(k, 12, 12, 12));
    expect(beats).toHaveLength(MAX_BEAT_POINTS);
    expect(beats[0].index).toBe(5);
  });

  it("joins history beats with live beats that came in while it loaded, without repeating a cycle", () => {
    const merged = mergeBeats([beat(0, 12, 12, 12), beat(1, 12, 12, 12)], [beat(1, 12, 12, 12), beat(2, 12, 12, 12)]);
    expect(merged.map((b) => b.index)).toEqual([0, 1, 2]);
  });
});
