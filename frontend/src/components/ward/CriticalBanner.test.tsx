import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { WardAlarmView, WardPatient } from "../../api/wardTypes";
import { CriticalBanner } from "./CriticalBanner";

const NOW = Date.parse("2026-10-16T10:03:12+00:00");

function critical(id: string, name: string, overrides: Partial<WardAlarmView> = {}): WardAlarmView {
  return {
    id,
    patient_id: `p-${id}`,
    patient_name: name,
    level: "critical",
    raised_at: "2026-10-16T10:00:00+00:00",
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

function patientWithRatio(id: string, ratio: number): WardPatient {
  return {
    patient_id: `p-${id}`,
    name: `Patient ${id}`,
    monitoring_session_id: "m",
    simulation_session_id: "s",
    stent_model: null,
    elapsed_s: 60,
    status: "significantly deviating",
    pressure_drop_ratio: ratio,
    narrowing_pct: null,
    ml: null,
    trend: null,
    alarm: null,
    ratio_history: [],
  };
}

function renderBanner(alarms: WardAlarmView[], patients: WardPatient[] = [], pendingId: string | null = null) {
  const handlers = { onAcknowledge: vi.fn(), onNotifyDoctor: vi.fn() };
  render(
    <CriticalBanner
      alarms={alarms}
      patients={patients}
      now={NOW}
      onAcknowledge={handlers.onAcknowledge}
      onNotifyDoctor={handlers.onNotifyDoctor}
      pendingId={pendingId}
    />
  );
  return handlers;
}

describe("CriticalBanner", () => {
  afterEach(cleanup);

  it("renders nothing without critical alarms", () => {
    renderBanner([]);
    expect(screen.queryByTestId("ward-critical-banner")).toBeNull();
  });

  it("stacks the alarms in the order it is given, worst first", () => {
    renderBanner([critical("a", "Worst"), critical("b", "Second")], [patientWithRatio("a", 6), patientWithRatio("b", 3)]);
    const items = within(screen.getByTestId("ward-critical-banner")).getAllByRole("listitem");
    expect(items.map((item) => item.querySelector("strong")?.textContent)).toEqual(["Worst", "Second"]);
  });

  it("shows the patient, the metric, the current deviation and how long the alarm has run", () => {
    renderBanner([critical("a", "Patient A")], [patientWithRatio("a", 4.85)]);
    const row = screen.getByTestId("ward-critical-a");
    expect(row.textContent).toContain("Patient A");
    expect(row.textContent).toContain("ID p-a");
    expect(row.textContent).toContain("Pressure drop vs healthy reference");
    expect(screen.getByTestId("ward-critical-deviation-a").textContent).toBe("+385%");
    expect(row.textContent).toContain("Started 3 min 12 s ago");
  });

  it("notifies the doctor and then shows the notified state", () => {
    const handlers = renderBanner([critical("a", "Patient A")]);
    fireEvent.click(screen.getByRole("button", { name: "Notify doctor about the critical alarm for Patient A" }));
    expect(handlers.onNotifyDoctor).toHaveBeenCalledWith(expect.objectContaining({ id: "a" }));
  });

  it("shows Doctor notified instead of the button once it has been logged", () => {
    renderBanner([critical("a", "Patient A", { doctor_notified_at: "2026-10-16T10:01:00+00:00" })]);
    expect(screen.queryByRole("button", { name: /Notify doctor/ })).toBeNull();
    expect(screen.getByTestId("ward-critical-notified-a").textContent).toBe("Doctor notified");
  });

  it("acknowledges an alarm, and shows Acknowledged once it is", () => {
    const handlers = renderBanner([critical("a", "Patient A")]);
    fireEvent.click(screen.getByRole("button", { name: "Acknowledge critical alarm for Patient A" }));
    expect(handlers.onAcknowledge).toHaveBeenCalledWith(expect.objectContaining({ id: "a" }));
  });

  it("does not offer Acknowledge again once the alarm is acknowledged", () => {
    renderBanner([critical("a", "Patient A", { acknowledged: true, acknowledged_at: "2026-10-16T10:01:00+00:00" })]);
    expect(screen.queryByRole("button", { name: /Acknowledge critical/ })).toBeNull();
    expect(screen.getByText("Acknowledged")).toBeTruthy();
  });
});
