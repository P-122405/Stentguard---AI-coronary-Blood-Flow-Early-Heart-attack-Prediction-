import { describe, expect, it } from "vitest";

import type { WardAlarmView, WardPatient } from "../api/wardTypes";
import {
  SILENCE_DURATION_MS,
  announcementFor,
  hasUnacknowledgedCritical,
  isSilenced,
  newAlarms,
  shouldRepeatUrgentTone,
  silenceRemainingSeconds,
  sortWardTiles,
  tileStatusText,
} from "./alarmRules";

function alarm(overrides: Partial<WardAlarmView> = {}): WardAlarmView {
  return {
    id: "a1",
    patient_id: "p1",
    patient_name: "Patient X",
    level: "warning",
    raised_at: "2026-10-16T10:00:00+00:00",
    cause: "deviating from the healthy range",
    acknowledged: false,
    acknowledged_at: null,
    cleared_at: null,
    clear_reason: null,
    ...overrides,
  };
}

function patient(name: string, alarmView: WardAlarmView | null = null, elapsed: number | null = 5): WardPatient {
  return {
    patient_id: `id-${name}`,
    name,
    monitoring_session_id: "m",
    simulation_session_id: "s",
    elapsed_s: elapsed,
    status: elapsed === null ? null : "within healthy range",
    pressure_drop_ratio: null,
    narrowing_pct: null,
    ml: null,
    trend: null,
    alarm: alarmView,
    ratio_history: [],
  };
}

describe("sortWardTiles", () => {
  it("puts critical first, then warning, then no alarm", () => {
    const sorted = sortWardTiles([
      patient("Calm"),
      patient("Warn", alarm({ level: "warning" })),
      patient("Crit", alarm({ id: "c", level: "critical" })),
    ]);
    expect(sorted.map((p) => p.name)).toEqual(["Crit", "Warn", "Calm"]);
  });

  it("puts unacknowledged alarms first within the same level", () => {
    const sorted = sortWardTiles([
      patient("Acked", alarm({ id: "x", level: "critical", acknowledged: true })),
      patient("Fresh", alarm({ id: "y", level: "critical", acknowledged: false })),
    ]);
    expect(sorted.map((p) => p.name)).toEqual(["Fresh", "Acked"]);
  });

  it("orders patients with no alarm by name and does not mutate the input", () => {
    const input = [patient("Charlie"), patient("Alpha"), patient("Bravo")];
    const before = input.map((p) => p.name);
    expect(sortWardTiles(input).map((p) => p.name)).toEqual(["Alpha", "Bravo", "Charlie"]);
    expect(input.map((p) => p.name)).toEqual(before);
  });
});

describe("alarm sound rules", () => {
  it("finds only alarms whose id has not been seen", () => {
    const alarms = [alarm({ id: "a" }), alarm({ id: "b" })];
    expect(newAlarms(alarms, new Set(["a"])).map((a) => a.id)).toEqual(["b"]);
  });

  it("detects an unacknowledged critical alarm", () => {
    expect(hasUnacknowledgedCritical([alarm({ level: "warning" })])).toBe(false);
    expect(hasUnacknowledgedCritical([alarm({ level: "critical", acknowledged: true })])).toBe(false);
    expect(hasUnacknowledgedCritical([alarm({ level: "critical" })])).toBe(true);
  });

  it("repeats the urgent tone only while a critical is unacknowledged and sound is not silenced", () => {
    const now = 1_000_000;
    const critical = [alarm({ level: "critical" })];
    expect(shouldRepeatUrgentTone(critical, null, now)).toBe(true);
    expect(shouldRepeatUrgentTone(critical, now + SILENCE_DURATION_MS, now)).toBe(false);
    expect(shouldRepeatUrgentTone(critical, now - 1, now)).toBe(true);
    expect(shouldRepeatUrgentTone([alarm({ level: "warning" })], null, now)).toBe(false);
  });

  it("counts a silence down in whole seconds and never below zero", () => {
    expect(isSilenced(2000, 1999)).toBe(true);
    expect(isSilenced(2000, 2000)).toBe(false);
    expect(silenceRemainingSeconds(120_000, 0)).toBe(120);
    expect(silenceRemainingSeconds(1_500, 1_000)).toBe(1);
    expect(silenceRemainingSeconds(1_000, 5_000)).toBe(0);
  });
});

describe("announcements and status text", () => {
  it("describes an alarm for a screen reader", () => {
    expect(announcementFor(alarm({ level: "critical", cause: "significantly deviating" }))).toBe(
      "Critical alarm, Patient X: significantly deviating"
    );
  });

  it("says when a patient has no reading yet", () => {
    expect(tileStatusText(patient("New", null, null))).toBe("Waiting for the first reading");
    expect(tileStatusText(patient("Live", null, 12))).toBe("within healthy range");
  });
});
