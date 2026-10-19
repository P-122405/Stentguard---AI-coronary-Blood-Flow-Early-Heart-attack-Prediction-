import { describe, expect, it } from "vitest";

import type { WardAlarmView, WardPatient } from "../api/wardTypes";
import { linearFit } from "./fit";
import {
  currentDeviation,
  fastestRising,
  formatStatusCounts,
  longestWaitingCritical,
  statusCounts,
  waitingText,
} from "./wardInsights";

const NOW_MS = Date.parse("2026-10-16T10:05:00Z");

function patient(name: string, overrides: Partial<WardPatient> = {}): WardPatient {
  return {
    patient_id: `p-${name.toLowerCase().replace(/\s/g, "-")}`,
    name,
    monitoring_session_id: `m-${name}`,
    simulation_session_id: `s-${name}`,
    stent_model: "DES",
    elapsed_s: 60,
    status: "within healthy range",
    pressure_drop_ratio: 1.0,
    narrowing_pct: 10,
    ml: null,
    trend: null,
    alarm: null,
    ratio_history: [],
    ...overrides,
  };
}

/** A ratio history of 61 points a second, the ratio rising by `ratePerS` (per second) from `start`. */
function ratioHistory(start: number, ratePerS: number): WardPatient["ratio_history"] {
  return Array.from({ length: 61 }, (_, t) => ({ t, ratio: start + ratePerS * t }));
}

function alarm(overrides: Partial<WardAlarmView> = {}): WardAlarmView {
  return {
    id: "a",
    patient_id: "p-d",
    patient_name: "Patient D",
    level: "critical",
    raised_at: "2026-10-16T10:03:00Z",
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

describe("linearFit", () => {
  it("recovers the slope of a straight line, with r2 of 1", () => {
    const fit = linearFit([0, 1, 2, 3].map((t) => ({ t, v: 5 + 2 * t })));
    expect(fit?.slope).toBeCloseTo(2);
    expect(fit?.r2).toBeCloseTo(1);
    expect(fit?.spanS).toBe(3);
  });

  it("gives a flat line a slope of zero and an r2 of one", () => {
    const fit = linearFit([0, 1, 2].map((t) => ({ t, v: 7 })));
    expect(fit?.slope).toBe(0);
    expect(fit?.r2).toBe(1);
  });

  it("is null with one point or no spread in time", () => {
    expect(linearFit([{ t: 0, v: 1 }])).toBeNull();
    expect(linearFit([{ t: 2, v: 1 }, { t: 2, v: 5 }])).toBeNull();
  });
});

describe("statusCounts and formatStatusCounts", () => {
  it("counts the patients in each status", () => {
    const patients = [
      patient("A", { status: "within healthy range" }),
      patient("B", { status: "deviating" }),
      patient("C", { status: "deviating" }),
      patient("D", { status: "significantly deviating" }),
      patient("E", { status: null }),
    ];
    expect(statusCounts(patients)).toEqual({ critical: 1, warning: 2, normal: 1, noReading: 1 });
  });

  it("writes the non-zero counts, most severe first", () => {
    expect(formatStatusCounts({ critical: 1, warning: 3, normal: 4, noReading: 0 })).toBe("1 Critical · 3 Warning · 4 Normal");
    expect(formatStatusCounts({ critical: 0, warning: 0, normal: 0, noReading: 0 })).toBe("No patients");
  });
});

describe("longestWaitingCritical", () => {
  it("picks the unacknowledged, active critical raised longest ago", () => {
    const found = longestWaitingCritical(
      [
        alarm({ id: "old", raised_at: "2026-10-16T10:01:00Z" }),
        alarm({ id: "new", raised_at: "2026-10-16T10:04:00Z" }),
      ],
      NOW_MS
    );
    expect(found?.alarm.id).toBe("old");
    expect(found?.waitedS).toBe(240);
  });

  it("ignores acknowledged, resolved and warning alarms", () => {
    expect(
      longestWaitingCritical(
        [
          alarm({ acknowledged: true }),
          alarm({ id: "r", cleared_at: "2026-10-16T10:02:00Z" }),
          alarm({ id: "w", level: "warning" }),
        ],
        NOW_MS
      )
    ).toBeNull();
  });

  it("says who has waited and for how long", () => {
    const found = longestWaitingCritical([alarm({ raised_at: "2026-10-16T10:03:00Z" })], NOW_MS);
    expect(waitingText(found!, "Patient D")).toBe("Patient D has waited 2 min 0 s");
  });
});

describe("fastestRising", () => {
  it("picks the patient whose deviation rises fastest, when the rise is steady", () => {
    const patients = [
      patient("Slow", { ratio_history: ratioHistory(1.0, 0.0002) }),
      patient("Fast", { ratio_history: ratioHistory(1.0, 0.002) }),
      patient("Flat", { ratio_history: ratioHistory(1.5, 0) }),
    ];
    const found = fastestRising(patients);
    expect(found?.patient.name).toBe("Fast");
    expect(found?.pctPerMin).toBeCloseTo(12, 3);
  });

  it("does not name a patient who is falling, flat, or too slow", () => {
    expect(fastestRising([patient("Falling", { ratio_history: ratioHistory(2, -0.002) })])).toBeNull();
    expect(fastestRising([patient("Flat", { ratio_history: ratioHistory(2, 0) })])).toBeNull();
    expect(fastestRising([patient("Slow", { ratio_history: ratioHistory(1, 0.00001) })])).toBeNull();
  });

  it("does not name a patient with too little history", () => {
    expect(fastestRising([patient("New", { ratio_history: [{ t: 0, ratio: 1 }, { t: 2, ratio: 1.1 }] })])).toBeNull();
  });
});

describe("currentDeviation", () => {
  it("shows the signed deviation, or no reading", () => {
    expect(currentDeviation(patient("A", { pressure_drop_ratio: 4.85 }))).toBe("+385%");
    expect(currentDeviation(patient("B", { pressure_drop_ratio: 0.98 }))).toBe("-2%");
    expect(currentDeviation(patient("C", { pressure_drop_ratio: null }))).toBe("no reading");
  });
});
