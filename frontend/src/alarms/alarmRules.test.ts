import { describe, expect, it } from "vitest";

import type { WardAlarmView, WardPatient } from "../api/wardTypes";
import {
  LOG_MAX_ENTRIES,
  alarmStatusOf,
  announcementFor,
  criticalStack,
  filterLog,
  formatElapsed,
  hasUnacknowledgedCritical,
  newAlarms,
  shouldRepeatUrgentTone,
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
    metric: "Pressure drop vs healthy reference",
    value_pct: 20,
    acknowledged: false,
    acknowledged_at: null,
    doctor_notified_at: null,
    cleared_at: null,
    clear_reason: null,
    ...overrides,
  };
}

function patient(
  name: string,
  alarmView: WardAlarmView | null = null,
  elapsed: number | null = 5,
  ratio: number | null = null
): WardPatient {
  return {
    patient_id: `id-${name}`,
    name,
    monitoring_session_id: "m",
    simulation_session_id: "s",
    stent_model: null,
    elapsed_s: elapsed,
    status: elapsed === null ? null : "within healthy range",
    pressure_drop_ratio: ratio,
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

  it("repeats the urgent tone only while a critical is unacknowledged and sound is not muted", () => {
    const critical = [alarm({ level: "critical" })];
    expect(shouldRepeatUrgentTone(critical, false)).toBe(true);
    expect(shouldRepeatUrgentTone(critical, true)).toBe(false);
    expect(shouldRepeatUrgentTone([alarm({ level: "critical", acknowledged: true })], false)).toBe(false);
    expect(shouldRepeatUrgentTone([alarm({ level: "warning" })], false)).toBe(false);
  });
});

describe("alarm status", () => {
  it("is active until acknowledged, acknowledged after, and resolved once cleared", () => {
    expect(alarmStatusOf(alarm())).toBe("active");
    expect(alarmStatusOf(alarm({ acknowledged: true }))).toBe("acknowledged");
    expect(alarmStatusOf(alarm({ acknowledged: true, cleared_at: "2026-10-16T10:05:00+00:00" }))).toBe("resolved");
  });
});

describe("criticalStack", () => {
  function withRatio(id: string, name: string, ratio: number, raisedAt = "2026-10-16T10:00:00+00:00") {
    return {
      alarm: alarm({ id, patient_id: `p-${id}`, patient_name: name, level: "critical", raised_at: raisedAt }),
      patient: { ...patient(name, null, 5, ratio), patient_id: `p-${id}` },
    };
  }

  it("orders active critical alarms worst first by current deviation", () => {
    const rows = [withRatio("a", "Mild critical", 2.5), withRatio("b", "Worst", 6), withRatio("c", "Middle", 3.5)];
    const stack = criticalStack(
      rows.map((row) => row.alarm),
      rows.map((row) => row.patient)
    );
    expect(stack.map((a) => a.patient_name)).toEqual(["Worst", "Middle", "Mild critical"]);
  });

  it("leaves out warnings and resolved critical alarms", () => {
    const warning = alarm({ id: "w", level: "warning" });
    const resolved = alarm({ id: "r", level: "critical", patient_id: "p-r", cleared_at: "2026-10-16T10:05:00+00:00" });
    const live = alarm({ id: "l", level: "critical", patient_id: "p-l" });
    expect(criticalStack([warning, resolved, live], []).map((a) => a.id)).toEqual(["l"]);
  });

  it("puts a patient with no current reading after the others", () => {
    const known = withRatio("a", "Known", 2);
    const unknown = alarm({ id: "u", level: "critical", patient_id: "p-missing" });
    expect(criticalStack([unknown, known.alarm], [known.patient]).map((a) => a.id)).toEqual(["a", "u"]);
  });
});

describe("alarm log", () => {
  it("shows only unresolved alarms for the Active filter and everything for All", () => {
    const entries = [
      alarm({ id: "live" }),
      alarm({ id: "done", cleared_at: "2026-10-16T10:05:00+00:00", clear_reason: "improved" }),
    ];
    expect(filterLog(entries, "active").map((a) => a.id)).toEqual(["live"]);
    expect(filterLog(entries, "all").map((a) => a.id)).toEqual(["live", "done"]);
  });

  it("never shows more than the cap, keeping the newest entries in order", () => {
    const entries = Array.from({ length: LOG_MAX_ENTRIES + 10 }, (_, i) => alarm({ id: `e${i}` }));
    const rows = filterLog(entries, "all");
    expect(rows).toHaveLength(LOG_MAX_ENTRIES);
    expect(rows[0].id).toBe("e0");
  });
});

describe("formatElapsed", () => {
  it("writes seconds, then minutes and seconds, then hours and minutes", () => {
    expect(formatElapsed(42_000)).toBe("42 s");
    expect(formatElapsed(192_000)).toBe("3 min 12 s");
    expect(formatElapsed(3_900_000)).toBe("1 h 5 min");
    expect(formatElapsed(-5)).toBe("0 s");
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
