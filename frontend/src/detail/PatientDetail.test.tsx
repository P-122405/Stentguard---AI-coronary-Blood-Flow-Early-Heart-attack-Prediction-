import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { SeriesPoint } from "../api/historyTypes";
import type { WardAlarmView, WardPatient } from "../api/wardTypes";
import type { WardActions } from "../hooks/useWardActions";

const state = vi.hoisted(() => ({
  latestFrame: null as unknown,
  points: [] as unknown[],
  historyState: "ready" as "loading" | "ready" | "error",
  connect: vi.fn(),
}));

vi.mock("../hooks/useSimulationStream", () => ({
  useSimulationStream: () => ({ connect: state.connect, latestFrame: state.latestFrame }),
}));

vi.mock("./usePatientSeries", () => ({
  usePatientSeries: () => ({ points: state.points, beats: [], historyState: state.historyState }),
}));

// The real canvas is not drawn in jsdom. The stub reports how many points the chart was given.
vi.mock("./SignalChart", () => ({
  SignalChart: (props: { points: unknown[]; metric: string }) => (
    <div data-testid="chart-stub" data-count={props.points.length} data-metric={props.metric} />
  ),
}));

import { PatientDetail } from "./PatientDetail";

const THRESHOLDS = { warning_deviation_pct: 8, critical_deviation_pct: 225, warning_narrowing_pct: 10, critical_narrowing_pct: 50, clear_after_s: 10 };

function patient(overrides: Partial<WardPatient> = {}): WardPatient {
  return {
    patient_id: "p-d-0001-long-id",
    name: "Patient D",
    monitoring_session_id: "m-d",
    simulation_session_id: "sim-d",
    stent_model: "DES 3.0x18mm (failing)",
    elapsed_s: 60,
    status: "significantly deviating",
    pressure_drop_ratio: 3.4,
    narrowing_pct: 50,
    ml: null,
    trend: null,
    alarm: null,
    ratio_history: [],
    ...overrides,
  };
}

function alarm(overrides: Partial<WardAlarmView> = {}): WardAlarmView {
  return {
    id: "alarm-d",
    patient_id: "p-d-0001-long-id",
    patient_name: "Patient D",
    level: "critical",
    raised_at: "2026-10-16T10:00:05Z",
    cause: "Significantly deviating",
    metric: "Pressure drop vs healthy reference",
    value_pct: 240,
    acknowledged: false,
    acknowledged_at: null,
    doctor_notified_at: null,
    cleared_at: null,
    clear_reason: null,
    ...overrides,
  };
}

/** One point a second for `seconds`, with a steady patient drop of 24 mmHg against 12 mmHg. */
function points(seconds: number): SeriesPoint[] {
  const start = Date.parse("2026-10-16T10:00:00Z");
  return Array.from({ length: seconds + 1 }, (_, t) => ({
    t,
    at: new Date(start + t * 1000).toISOString(),
    patient_pressure_drop_mmhg: 24,
    reference_pressure_drop_mmhg: 12,
    pressure_drop_ratio: 2,
    status: "significantly deviating" as const,
    ml_flow_state: "severe",
    ml_agrees_with_status: true,
    patient_flow_ml_s: 2,
    reference_flow_ml_s: 2,
    patient_velocity_m_s: 0.5,
    reference_velocity_m_s: 0.2,
  }));
}

function actions(overrides: Partial<WardActions> = {}): WardActions {
  return {
    pendingId: null,
    actionError: null,
    acknowledge: vi.fn(async () => {}),
    notifyDoctor: vi.fn(async () => {}),
    setActionError: vi.fn(),
    ...overrides,
  };
}

function renderDetail(overrides: { patient?: WardPatient | null; alarms?: WardAlarmView[]; actions?: WardActions; onBack?: () => void } = {}) {
  const onBack = overrides.onBack ?? vi.fn();
  const acts = overrides.actions ?? actions();
  render(
    <PatientDetail
      patient={overrides.patient === undefined ? patient() : overrides.patient}
      thresholds={THRESHOLDS}
      alarms={overrides.alarms ?? []}
      log={overrides.alarms ?? []}
      actions={acts}
      onBack={onBack}
      now={Date.parse("2026-10-16T10:00:40Z")}
    />
  );
  return { onBack, acts };
}

describe("PatientDetail", () => {
  beforeEach(() => {
    state.latestFrame = null;
    state.points = points(40);
    state.historyState = "ready";
    state.connect.mockReset();
  });

  afterEach(cleanup);

  it("attaches to the patient's own ward session stream", () => {
    renderDetail();
    expect(state.connect).toHaveBeenCalledWith("/simulation/sim-d/stream");
  });

  it("shows the header: name, short ID, stent, and the status badge", () => {
    renderDetail();
    const header = screen.getByTestId("detail-header");
    expect(within(header).getByText("Patient D")).toBeTruthy();
    expect(within(header).getByText("ID p-d-0001")).toBeTruthy();
    expect(within(header).getByText("DES 3.0x18mm (failing)")).toBeTruthy();
    expect(screen.getByTestId("detail-status-badge").textContent).toBe("Critical");
  });

  it("shows the KPI values: current, baseline, deviation, status time and alarm time", () => {
    renderDetail({ alarms: [alarm()] });
    expect(screen.getByTestId("kpi-current").textContent).toContain("24.0 mmHg");
    expect(screen.getByTestId("kpi-baseline").textContent).toContain("12.0 mmHg");
    expect(screen.getByTestId("kpi-deviation").textContent).toContain("+100%");
    expect(screen.getByTestId("kpi-status-time").textContent).toContain("00:40");
    expect(screen.getByTestId("kpi-since-alarm").textContent).toContain("00:35");
  });

  it("says there is no alarm yet when none is logged", () => {
    renderDetail({ alarms: [] });
    expect(screen.getByTestId("kpi-since-alarm").textContent).toContain("None");
  });

  it("narrows the chart to the chosen time window, and 1 min is the newest minute", () => {
    renderDetail();
    expect(screen.getByTestId("chart-stub").getAttribute("data-count")).toBe("41");
    fireEvent.click(screen.getByTestId("detail-window-1m"));
    expect(screen.getByTestId("detail-window-1m").getAttribute("aria-pressed")).toBe("true");
    expect(screen.getByTestId("detail-window-5m").getAttribute("aria-pressed")).toBe("false");
    expect(screen.getByTestId("chart-stub").getAttribute("data-count")).toBe("41");
    fireEvent.click(screen.getByTestId("detail-window-all"));
    expect(screen.getByTestId("chart-stub").getAttribute("data-count")).toBe("41");
  });

  it("drops older points for the 1 min window once the history is longer than a minute", () => {
    state.points = points(300);
    renderDetail();
    fireEvent.click(screen.getByTestId("detail-window-1m"));
    expect(Number(screen.getByTestId("chart-stub").getAttribute("data-count"))).toBe(61);
    fireEvent.click(screen.getByTestId("detail-window-5m"));
    expect(Number(screen.getByTestId("chart-stub").getAttribute("data-count"))).toBe(301);
  });

  it("switches the metric the chart shows", () => {
    renderDetail();
    expect(screen.getByTestId("chart-stub").getAttribute("data-metric")).toBe("deviation");
    fireEvent.click(screen.getByTestId("detail-metric-pressure"));
    expect(screen.getByTestId("chart-stub").getAttribute("data-metric")).toBe("pressure");
  });

  it("shows the ML class as a model prediction, not a diagnosis", () => {
    state.latestFrame = { t: 40, ml_prediction: { flow_state: "moderate", confidence: 0.8 } };
    renderDetail();
    const badge = screen.getByTestId("detail-ml-badge");
    expect(badge.textContent).toContain("moderate");
    expect(badge.textContent).toContain("model prediction, not a diagnosis");
  });

  it("shows warming up before the first ML prediction", () => {
    renderDetail();
    expect(screen.getByTestId("detail-ml-badge").textContent).toContain("warming up");
  });

  it("shows the ML and physics disagreement note from the backend flag", () => {
    state.latestFrame = {
      t: 40,
      comparison: { status: "significantly deviating", ml_flow_state: "mild", ml_agrees_with_status: false },
    };
    renderDetail();
    const note = screen.getByTestId("method-disagreement");
    expect(note.textContent).toContain("The two methods disagree");
  });

  it("returns to the ward with Back", () => {
    const { onBack } = renderDetail();
    fireEvent.click(screen.getByTestId("detail-back"));
    expect(onBack).toHaveBeenCalledOnce();
  });

  it("acknowledges and notifies the doctor through the shared actions, like the banner", () => {
    const { acts } = renderDetail({ alarms: [alarm()] });
    fireEvent.click(screen.getByRole("button", { name: "Notify doctor about the critical alarm for Patient D" }));
    expect(acts.notifyDoctor).toHaveBeenCalledWith(expect.objectContaining({ id: "alarm-d" }));
    fireEvent.click(screen.getByRole("button", { name: "Acknowledge critical alarm for Patient D" }));
    expect(acts.acknowledge).toHaveBeenCalledWith(expect.objectContaining({ id: "alarm-d" }));
  });

  it("says so when the patient is not in the ward", () => {
    renderDetail({ patient: null });
    expect(screen.getByText(/not in the ward/)).toBeTruthy();
  });

  it("warns when the history could not load, while live readings still appear", () => {
    state.historyState = "error";
    renderDetail();
    expect(screen.getByText(/Could not load the earlier history/)).toBeTruthy();
  });
});
