import { describe, expect, it } from "vitest";

import type { SeriesPoint } from "../api/historyTypes";
import type { ComparisonStatus } from "../api/types";
import type { WardAlarmView } from "../api/wardTypes";
import {
  MAX_GAP_S,
  ML_DISAGREE_PCT,
  ML_MIN_COMPARABLE,
  alarmCounts,
  buildPatientInsights,
  deviationTrend,
  mlAgreement,
  peakDeviation,
  rulePeakDeviation,
  ruleCriticalNow,
  ruleDoctorNotPaged,
  ruleMlDisagreement,
  ruleRecovered,
  ruleRisingDeviation,
  ruleUnacknowledged,
  timeInStatus,
  type PatientInsightInput,
} from "./patientInsights";

const START_MS = Date.parse("2026-10-16T10:00:00Z");

/** A sample point `t` seconds into the run, with the given status and deviation (pressure-drop ratio = 1 + pct/100). */
function point(t: number, status: ComparisonStatus, pct: number, agrees: boolean | null = true): SeriesPoint {
  return {
    t,
    at: new Date(START_MS + t * 1000).toISOString(),
    patient_pressure_drop_mmhg: 12 * (1 + pct / 100),
    reference_pressure_drop_mmhg: 12,
    pressure_drop_ratio: 1 + pct / 100,
    status,
    ml_flow_state: agrees === null ? null : "mild",
    ml_agrees_with_status: agrees,
    patient_flow_ml_s: 2,
    reference_flow_ml_s: 2,
    patient_velocity_m_s: 0.4,
    reference_velocity_m_s: 0.2,
  };
}

/** `count` points, one every `step` seconds, all with one status and deviation. */
function run(from: number, count: number, step: number, status: ComparisonStatus, pct: number, agrees: boolean | null = true): SeriesPoint[] {
  return Array.from({ length: count }, (_, k) => point(from + k * step, status, pct, agrees));
}

function alarm(overrides: Partial<WardAlarmView> = {}): WardAlarmView {
  return {
    id: "a1",
    patient_id: "p1",
    patient_name: "Patient D",
    level: "critical",
    raised_at: new Date(START_MS).toISOString(),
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

function input(overrides: Partial<PatientInsightInput> = {}): PatientInsightInput {
  return {
    points: [],
    alarms: [],
    nowMs: START_MS + 600_000,
    warningDeviationPct: 8,
    ...overrides,
  };
}

describe("timeInStatus", () => {
  it("gives each status the time up to the next point, and the last point one sample", () => {
    const points = [
      ...run(0, 10, 1, "within healthy range", 0),
      ...run(10, 30, 1, "deviating", 30),
      point(40, "significantly deviating", 300),
    ];
    const time = timeInStatus(points);
    expect(time.normal).toBe(10);
    expect(time.warning).toBe(30);
    expect(time.critical).toBe(0.25);
    expect(time.total).toBeCloseTo(40.25);
  });

  it("does not count a pause in the stream as time in a status", () => {
    const points = [point(0, "deviating", 30), point(60, "deviating", 30)];
    expect(timeInStatus(points).warning).toBe(MAX_GAP_S + 0.25);
  });

  it("is all zeros with no points", () => {
    expect(timeInStatus([])).toEqual({ normal: 0, warning: 0, critical: 0, total: 0 });
  });
});

describe("alarmCounts", () => {
  it("counts warnings, criticals, acknowledged and doctor-notified alarms", () => {
    const counts = alarmCounts([
      alarm({ id: "1", level: "warning", acknowledged: true }),
      alarm({ id: "2", level: "critical", doctor_notified_at: "2026-10-16T10:01:00Z" }),
      alarm({ id: "3", level: "critical" }),
    ]);
    expect(counts).toEqual({ warnings: 1, criticals: 2, acknowledged: 1, doctorNotified: 1, total: 3 });
  });
});

describe("peakDeviation", () => {
  it("finds the largest deviation and when it happened", () => {
    const points = [point(0, "deviating", 20), point(30, "significantly deviating", 240), point(50, "deviating", 60)];
    expect(peakDeviation(points)).toMatchObject({ pct: 240, t: 30 });
  });

  it("is null with no points", () => {
    expect(peakDeviation([])).toBeNull();
  });
});

describe("mlAgreement", () => {
  it("gives the share of comparable readings where the ML class and the physics agree", () => {
    const points = [
      ...run(0, 60, 1, "deviating", 30, true),
      ...run(60, 20, 1, "deviating", 30, false),
      point(80, "deviating", 30, null),
    ];
    const agreement = mlAgreement(points);
    expect(agreement.comparable).toBe(80);
    expect(agreement.agree).toBe(60);
    expect(agreement.agreePct).toBeCloseTo(75);
    expect(agreement.disagreePct).toBeCloseTo(25);
  });

  it("is null when nothing is comparable yet", () => {
    expect(mlAgreement(run(0, 5, 1, "within healthy range", 0, null))).toMatchObject({
      comparable: 0,
      agreePct: null,
      disagreePct: null,
    });
  });
});

describe("deviationTrend", () => {
  it("measures the slope in percent per minute over the last ten minutes", () => {
    const points = Array.from({ length: 601 }, (_, t) => point(t, "deviating", 10 + t * 0.05));
    const trend = deviationTrend(points);
    expect(trend?.pctPerMin).toBeCloseTo(3, 5);
    expect(trend?.spanS).toBe(60);
    expect(trend?.r2).toBeCloseTo(1, 6);
  });
});

describe("insight rules: each triggers when true and stays silent when not", () => {
  it("critical now: triggers while the newest point is critical, with how long and how long unacknowledged", () => {
    const points = [point(0, "deviating", 30), ...run(10, 260, 1, "significantly deviating", 300)];
    const nowMs = START_MS + 270_000;
    const line = ruleCriticalNow(
      input({ points, alarms: [alarm({ raised_at: new Date(START_MS + 10_000).toISOString() })], nowMs })
    );
    expect(line?.text).toBe("Critical for 4 min 19 s, unacknowledged for 4 min 20 s");
    expect(line?.urgency).toBe(100);
  });

  it("critical now: says acknowledged rather than unacknowledged once acknowledged", () => {
    const points = run(0, 30, 1, "significantly deviating", 300);
    const line = ruleCriticalNow(input({ points, alarms: [alarm({ acknowledged: true })] }));
    expect(line?.text).toMatch(/^Critical for .*, acknowledged$/);
  });

  it("critical now: silent when the newest point is not critical", () => {
    expect(ruleCriticalNow(input({ points: [...run(0, 30, 1, "significantly deviating", 300), point(31, "deviating", 30)] }))).toBeNull();
  });

  it("doctor not notified: triggers for an active critical alarm with no notification", () => {
    expect(ruleDoctorNotPaged(input({ alarms: [alarm()] }))?.text).toMatch(/No doctor has been notified/);
  });

  it("doctor not notified: silent once a doctor is notified, or with no active critical", () => {
    expect(ruleDoctorNotPaged(input({ alarms: [alarm({ doctor_notified_at: "2026-10-16T10:01:00Z" })] }))).toBeNull();
    expect(ruleDoctorNotPaged(input({ alarms: [alarm({ cleared_at: "2026-10-16T10:02:00Z" })] }))).toBeNull();
    expect(ruleDoctorNotPaged(input({ alarms: [alarm({ level: "warning" })] }))).toBeNull();
  });

  it("rising deviation: triggers on a steady climb of more than 2% a minute over a minute or more", () => {
    const points = Array.from({ length: 181 }, (_, t) => point(t, "deviating", 10 + t * 0.1));
    const line = ruleRisingDeviation(input({ points }));
    expect(line?.text).toBe("Deviation rising steadily over the last minute (+6.0%/min)");
  });

  it("rising deviation: silent when flat, falling, too slow, too short, or noisy", () => {
    expect(ruleRisingDeviation(input({ points: run(0, 181, 1, "deviating", 30) }))).toBeNull();
    expect(ruleRisingDeviation(input({ points: Array.from({ length: 181 }, (_, t) => point(t, "deviating", 60 - t * 0.1)) }))).toBeNull();
    expect(ruleRisingDeviation(input({ points: Array.from({ length: 181 }, (_, t) => point(t, "deviating", 10 + t * 0.001)) }))).toBeNull();
    expect(ruleRisingDeviation(input({ points: Array.from({ length: 30 }, (_, t) => point(t, "deviating", 10 + t * 0.1)) }))).toBeNull();
    const noisy = Array.from({ length: 181 }, (_, t) => point(t, "deviating", 10 + (t % 2 === 0 ? 0 : 20) + t * 0.1));
    expect(ruleRisingDeviation(input({ points: noisy }))).toBeNull();
  });

  it("ML disagreement: triggers at or above 25% disagreement over enough comparable readings", () => {
    const points = [...run(0, 60, 1, "deviating", 30, true), ...run(60, 40, 1, "deviating", 30, false)];
    const line = ruleMlDisagreement(input({ points }));
    expect(line?.text).toBe("ML assessment disagrees with physics 40% of the time, review recommended");
    expect(ML_DISAGREE_PCT).toBe(25);
  });

  it("ML disagreement: silent below the threshold, or with too few comparable readings", () => {
    expect(ruleMlDisagreement(input({ points: [...run(0, 90, 1, "deviating", 30, true), ...run(90, 10, 1, "deviating", 30, false)] }))).toBeNull();
    expect(ruleMlDisagreement(input({ points: run(0, ML_MIN_COMPARABLE - 1, 1, "deviating", 30, false) }))).toBeNull();
  });

  it("unacknowledged: triggers when alarms are open and the patient is not critical now", () => {
    const line = ruleUnacknowledged(input({ points: run(0, 5, 1, "deviating", 30), alarms: [alarm({ level: "warning" }), alarm({ id: "b", level: "warning" })] }));
    expect(line?.text).toBe("2 alarms still unacknowledged");
    expect(ruleUnacknowledged(input({ points: run(0, 5, 1, "deviating", 30), alarms: [alarm({ level: "warning", acknowledged: true })] }))).toBeNull();
  });

  it("unacknowledged: silent while critical now, which has its own line", () => {
    expect(ruleUnacknowledged(input({ points: run(0, 5, 1, "significantly deviating", 300), alarms: [alarm()] }))).toBeNull();
  });

  it("peak: triggers when the peak reached the warning threshold", () => {
    const line = rulePeakDeviation(input({ points: [point(0, "deviating", 12), point(72, "deviating", 45)] }));
    expect(line?.text).toBe("Peak deviation +45% at 1 min 12 s");
  });

  it("peak: silent when the peak stayed below the warning threshold", () => {
    expect(rulePeakDeviation(input({ points: [point(0, "within healthy range", 3)] }))).toBeNull();
  });

  it("recovered: triggers once back in the healthy range after a resolved alarm", () => {
    const points = [point(0, "significantly deviating", 300), ...run(10, 20, 1, "within healthy range", 2)];
    const line = ruleRecovered(input({ points, alarms: [alarm({ cleared_at: "2026-10-16T10:00:10Z", clear_reason: "returned to healthy range" })] }));
    expect(line?.text).toBe("Back within the healthy range for 19 s");
  });

  it("recovered: silent with no resolved alarm, or while not normal", () => {
    expect(ruleRecovered(input({ points: run(0, 20, 1, "within healthy range", 2), alarms: [] }))).toBeNull();
    expect(ruleRecovered(input({ points: run(0, 20, 1, "deviating", 30), alarms: [alarm({ cleared_at: "2026-10-16T10:00:10Z" })] }))).toBeNull();
  });
});

describe("buildPatientInsights", () => {
  it("returns only the true lines, most urgent first, at most three", () => {
    const points = [
      point(0, "significantly deviating", 300),
      ...Array.from({ length: 200 }, (_, k) => point(k + 1, "significantly deviating", 300 + k * 2, false)),
    ];
    const lines = buildPatientInsights(
      input({
        points,
        alarms: [alarm({ raised_at: new Date(START_MS).toISOString() })],
        nowMs: START_MS + 201_000,
      })
    );
    expect(lines.length).toBeLessThanOrEqual(3);
    expect(lines[0].id).toBe("critical-now");
    expect(lines.map((l) => l.id)).toContain("doctor-not-notified");
    for (let i = 1; i < lines.length; i += 1) expect(lines[i - 1].urgency).toBeGreaterThanOrEqual(lines[i].urgency);
  });

  it("returns nothing when no rule is true", () => {
    expect(buildPatientInsights(input({ points: run(0, 10, 1, "within healthy range", 0) }))).toEqual([]);
  });
});
