import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { WardAlarmView, WardPatient } from "../../api/wardTypes";
import { WardInsightsStrip } from "./WardInsightsStrip";

const NOW_MS = Date.parse("2026-10-16T10:05:00Z");

function patient(name: string, status: WardPatient["status"]): WardPatient {
  return {
    patient_id: "p-" + name.slice(-1).toLowerCase(),
    name,
    monitoring_session_id: "m",
    simulation_session_id: "s-" + name,
    stent_model: null,
    elapsed_s: 10,
    status,
    pressure_drop_ratio: 3,
    narrowing_pct: null,
    ml: null,
    trend: null,
    alarm: null,
    ratio_history: [],
  };
}

function criticalAlarm(patientId: string, raised: string): WardAlarmView {
  return {
    id: "alarm-" + patientId,
    patient_id: patientId,
    patient_name: "Patient D",
    level: "critical",
    raised_at: raised,
    cause: "Significantly deviating",
    metric: "Pressure drop vs healthy reference",
    value_pct: 300,
    acknowledged: false,
    acknowledged_at: null,
    doctor_notified_at: null,
    cleared_at: null,
    clear_reason: null,
  };
}

describe("WardInsightsStrip", () => {
  afterEach(cleanup);

  it("shows the status counts", () => {
    render(
      <WardInsightsStrip
        patients={[patient("Patient A", "within healthy range"), patient("Patient D", "significantly deviating")]}
        alarms={[]}
        nowMs={NOW_MS}
        onOpen={() => {}}
      />
    );
    expect(screen.getByTestId("ward-insights-counts").textContent).toBe("1 Critical · 1 Normal");
  });

  it("names the longest-waiting unacknowledged critical, and opens that patient when clicked", () => {
    const onOpen = vi.fn();
    const d = patient("Patient D", "significantly deviating");
    render(
      <WardInsightsStrip
        patients={[d]}
        alarms={[criticalAlarm(d.patient_id, "2026-10-16T10:03:00Z")]}
        nowMs={NOW_MS}
        onOpen={onOpen}
      />
    );
    const waiting = screen.getByTestId("ward-insight-waiting");
    expect(waiting.textContent).toContain("1 critical unacknowledged");
    expect(waiting.textContent).toContain("Patient D has waited 2 min 0 s");
    fireEvent.click(waiting);
    expect(onOpen).toHaveBeenCalledWith(d);
  });

  it("shows nothing for the waiting item once the critical alarm is acknowledged", () => {
    const d = patient("Patient D", "significantly deviating");
    render(
      <WardInsightsStrip
        patients={[d]}
        alarms={[{ ...criticalAlarm(d.patient_id, "2026-10-16T10:03:00Z"), acknowledged: true }]}
        nowMs={NOW_MS}
        onOpen={() => {}}
      />
    );
    expect(screen.queryByTestId("ward-insight-waiting")).toBeNull();
  });
});
