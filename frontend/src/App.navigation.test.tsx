/**
 * Navigation between the ward and a patient's detail view, and the critical banner on the detail view.
 * The panels are stubbed, so this checks the app shell: which view is shown, and what each view
 * receives from the one shared ward stream.
 */
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { WardAlarmView, WardPatient, WardSnapshot } from "./api/wardTypes";

const shared = vi.hoisted(() => ({ snapshot: null as unknown }));

vi.mock("./hooks/useWardStream", () => ({
  useWardStream: () => ({ snapshot: shared.snapshot, connection: "open" }),
}));

vi.mock("./components/DisclaimerBanner", () => ({ DisclaimerBanner: () => null }));
vi.mock("./components/SimulationPanel", () => ({ SimulationPanel: () => null }));
vi.mock("./components/StatusOverview", () => ({ StatusOverview: () => null }));
vi.mock("./components/ThemeToggle", () => ({ ThemeToggle: () => null }));

vi.mock("./components/ward/WardView", () => ({
  WardView: (props: { onOpenPatient: (request: unknown) => void }) => (
    <button
      type="button"
      data-testid="stub-open-card"
      onClick={() =>
        props.onOpenPatient({
          patientId: "p-d",
          monitoringSessionId: "m-d",
          simulationSessionId: "sim-d",
          label: "Patient D",
        })
      }
    >
      Open Patient D
    </button>
  ),
}));

vi.mock("./detail/PatientDetail", () => ({
  PatientDetail: (props: { patient: { name: string } | null; onBack: () => void }) => (
    <div data-testid="stub-detail">
      <span data-testid="stub-detail-patient">{props.patient?.name ?? "none"}</span>
      <button type="button" data-testid="stub-back" onClick={props.onBack}>
        Back
      </button>
    </div>
  ),
}));

import App from "./App";

function patient(): WardPatient {
  return {
    patient_id: "p-d",
    name: "Patient D",
    monitoring_session_id: "m-d",
    simulation_session_id: "sim-d",
    stent_model: "DES",
    elapsed_s: 10,
    status: "significantly deviating",
    pressure_drop_ratio: 3,
    narrowing_pct: 40,
    ml: null,
    trend: null,
    alarm: null,
    ratio_history: [],
  };
}

function criticalAlarm(): WardAlarmView {
  return {
    id: "alarm-d",
    patient_id: "p-d",
    patient_name: "Patient D",
    level: "critical",
    raised_at: "2026-10-16T10:00:00Z",
    cause: "Significantly deviating",
    metric: "Pressure drop vs healthy reference",
    value_pct: 200,
    acknowledged: false,
    acknowledged_at: null,
    doctor_notified_at: null,
    cleared_at: null,
    clear_reason: null,
  };
}

function snapshotWith(alarms: WardAlarmView[]): WardSnapshot {
  return {
    running: true,
    disclaimer: "Simulated ward",
    generated_at: "2026-10-16T10:00:10Z",
    thresholds: { warning_deviation_pct: 8, critical_deviation_pct: 225, warning_narrowing_pct: 10, critical_narrowing_pct: 50, clear_after_s: 10 },
    patients: [patient()],
    alarms,
    log: alarms,
  };
}

function viewOf(testId: string): HTMLElement {
  const el = screen.getByTestId(testId).closest(".app-view");
  if (!el) throw new Error(`no app view around ${testId}`);
  return el as HTMLElement;
}

describe("App navigation: ward and patient detail", () => {
  beforeEach(() => {
    // jsdom has no layout, so scrolling is stubbed; the app scrolls to the top when a patient opens.
    window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;
  });

  afterEach(cleanup);

  it("opens the detail view when a ward card is clicked, with that patient", () => {
    shared.snapshot = snapshotWith([]);
    render(<App />);
    expect(viewOf("stub-detail").hidden).toBe(true);

    fireEvent.click(screen.getByTestId("stub-open-card"));

    expect(viewOf("stub-detail").hidden).toBe(false);
    expect(screen.getByTestId("stub-detail-patient").textContent).toBe("Patient D");
  });

  it("returns to the ward from the detail view", () => {
    shared.snapshot = snapshotWith([]);
    render(<App />);
    fireEvent.click(screen.getByTestId("stub-open-card"));
    fireEvent.click(screen.getByTestId("stub-back"));

    expect(viewOf("stub-detail").hidden).toBe(true);
    expect(viewOf("stub-open-card").hidden).toBe(false);
  });

  it("keeps the critical banner visible on the detail view", () => {
    shared.snapshot = snapshotWith([criticalAlarm()]);
    render(<App />);
    fireEvent.click(screen.getByTestId("stub-open-card"));

    const banner = screen.getByTestId("ward-critical-banner");
    expect(viewOf("stub-detail").contains(banner)).toBe(true);
    expect(within(banner).getByText("1 critical alarm")).toBeTruthy();
  });
});
