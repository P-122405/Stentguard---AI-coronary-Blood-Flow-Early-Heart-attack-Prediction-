import { describe, expect, it } from "vitest";

import type { WardPatient } from "../api/wardTypes";
import type { SeriesPoint } from "../api/historyTypes";
import { deviationTrend } from "./patientInsights";
import { fastestRising } from "./wardInsights";
import { isRising, RISING_MIN_SPAN_S, RISING_WINDOW_S, risingFit } from "./rising";

/** A straight deviation series: `pct` at t=0, rising by `pctPerS` each second, for `seconds` seconds. */
function line(seconds: number, pct: number, pctPerS: number) {
  return Array.from({ length: seconds + 1 }, (_, t) => ({ t, v: pct + pctPerS * t }));
}

describe("the shared rising rule", () => {
  it("uses the last minute only", () => {
    // 10 minutes flat, then a steep minute: the fit is over the last minute, so it is steep.
    const series = [...line(540, 10, 0), ...line(60, 10, 0.1).map((p) => ({ t: p.t + 540, v: p.v }))];
    const fit = risingFit(series);
    expect(fit?.spanS).toBe(RISING_WINDOW_S);
    expect(fit?.pctPerMin).toBeCloseTo(6, 6);
    expect(isRising(fit)).toBe(true);
  });

  it("needs at least half a minute of span", () => {
    expect(risingFit(line(RISING_MIN_SPAN_S - 1, 10, 1))).toBeNull();
    expect(risingFit(line(RISING_MIN_SPAN_S, 10, 1))).not.toBeNull();
  });

  it("is not rising when steady rising is below 2 percent a minute, or the line fits poorly", () => {
    expect(isRising(risingFit(line(60, 10, 0.01)))).toBe(false);
    const noisy = Array.from({ length: 61 }, (_, t) => ({ t, v: 10 + (t % 2 === 0 ? 0 : 20) + 0.1 * t }));
    expect(isRising(risingFit(noisy))).toBe(false);
  });
});

describe("the patient view and the ward strip agree", () => {
  it("give the same rate for the same deviation data", () => {
    const seconds = 90;
    const ratioPerS = 0.002; // 0.2 % per second of deviation: 12 % per minute
    const points = Array.from({ length: seconds * 4 + 1 }, (_, k) => {
      const t = k * 0.25;
      return { t, at: "", status: "deviating", pressure_drop_ratio: 1 + (0.1 + ratioPerS * t) } as unknown as SeriesPoint;
    });
    const patient = {
      patient_id: "p",
      name: "Patient D",
      ratio_history: points.filter((p) => p.t >= seconds - 60).map((p) => ({ t: p.t, ratio: p.pressure_drop_ratio })),
    } as unknown as WardPatient;
    const patientRate = deviationTrend(points)?.pctPerMin;
    const wardRate = fastestRising([patient])?.pctPerMin;
    expect(patientRate).toBeCloseTo(12, 6);
    expect(wardRate).toBeCloseTo(12, 6);
  });
});
