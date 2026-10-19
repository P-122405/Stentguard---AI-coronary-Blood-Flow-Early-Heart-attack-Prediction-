import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { WardAlarmView } from "../../api/wardTypes";
import { AlarmLog } from "./AlarmLog";

function entry(id: string, overrides: Partial<WardAlarmView> = {}): WardAlarmView {
  return {
    id,
    patient_id: `p-${id}`,
    patient_name: `Patient ${id}`,
    level: "warning",
    raised_at: "2026-10-16T10:00:00+00:00",
    cause: "deviating",
    metric: "Pressure drop vs healthy reference",
    value_pct: 12,
    acknowledged: false,
    acknowledged_at: null,
    doctor_notified_at: null,
    cleared_at: null,
    clear_reason: null,
    ...overrides,
  };
}

const RESOLVED = entry("done", {
  cleared_at: "2026-10-16T10:04:00+00:00",
  clear_reason: "returned to healthy range",
  acknowledged: true,
});

function rowOf(id: string): HTMLElement {
  return screen.getByTestId(`ward-log-row-${id}`);
}

describe("AlarmLog", () => {
  afterEach(cleanup);

  it("shows active alarms by default and hides resolved ones", () => {
    render(<AlarmLog entries={[entry("live"), RESOLVED]} onAcknowledge={vi.fn()} pendingId={null} />);
    expect(screen.getByTestId("ward-log-row-live")).toBeTruthy();
    expect(screen.queryByTestId("ward-log-row-done")).toBeNull();
    expect(screen.getByTestId("ward-log-filter-active").getAttribute("aria-pressed")).toBe("true");
  });

  it("shows resolved alarms with their reason when All is chosen", () => {
    render(<AlarmLog entries={[entry("live"), RESOLVED]} onAcknowledge={vi.fn()} pendingId={null} />);
    fireEvent.click(screen.getByTestId("ward-log-filter-all"));
    expect(rowOf("done").textContent).toContain("Resolved");
    expect(rowOf("done").textContent).toContain("returned to healthy range");
  });

  it("lists the timestamp, patient, metric, value, level and status for each row", () => {
    render(<AlarmLog entries={[entry("a", { level: "critical", value_pct: 385 })]} onAcknowledge={vi.fn()} pendingId={null} />);
    const row = rowOf("a");
    expect(within(row).getByText("Patient a")).toBeTruthy();
    expect(within(row).getByText("Pressure drop vs healthy reference")).toBeTruthy();
    expect(within(row).getByText("+385%")).toBeTruthy();
    expect(within(row).getByText("Critical")).toBeTruthy();
    expect(within(row).getByText("Active")).toBeTruthy();
  });

  it("acknowledges an active row through the callback, with that row's alarm", () => {
    const onAcknowledge = vi.fn();
    render(<AlarmLog entries={[entry("a")]} onAcknowledge={onAcknowledge} pendingId={null} />);
    fireEvent.click(within(rowOf("a")).getByRole("button", { name: "Acknowledge warning alarm for Patient a" }));
    expect(onAcknowledge).toHaveBeenCalledWith(expect.objectContaining({ id: "a" }));
  });

  it("moves an acknowledged row to Acknowledged and offers no second acknowledge", () => {
    render(<AlarmLog entries={[entry("a", { acknowledged: true, acknowledged_at: "2026-10-16T10:01:00+00:00" })]} onAcknowledge={vi.fn()} pendingId={null} />);
    expect(rowOf("a").textContent).toContain("Acknowledged");
    expect(within(rowOf("a")).queryByRole("button")).toBeNull();
  });

  it("marks a row with a doctor notification", () => {
    render(<AlarmLog entries={[entry("a", { doctor_notified_at: "2026-10-16T10:01:00+00:00" })]} onAcknowledge={vi.fn()} pendingId={null} />);
    expect(rowOf("a").textContent).toContain("Doctor notified");
  });

  it("says so when there is nothing to show", () => {
    render(<AlarmLog entries={[]} onAcknowledge={vi.fn()} pendingId={null} />);
    expect(screen.getByTestId("ward-log-empty").textContent).toBe("No active alarms.");
    fireEvent.click(screen.getByTestId("ward-log-filter-all"));
    expect(screen.getByTestId("ward-log-empty").textContent).toBe("No alarms yet in this run.");
  });
});
