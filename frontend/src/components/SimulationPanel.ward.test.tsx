/**
 * Opening a ward tile in the patient view attaches to the session the ward already runs.
 * The ward owns that session: this view must never create a second monitoring session,
 * never start a simulation, and never stop the ward's session, not even when leaving.
 * `fetch` is mocked for every REST call and `MockWebSocket` stands in for the stream.
 */
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createMockCanvasContext, MockResizeObserver } from "../testUtils/mockCanvasContext";
import { MockWebSocket } from "../testUtils/mockWebSocket";
import type { WardAttachRequest } from "./ward/WardView";
import { SimulationPanel } from "./SimulationPanel";

const WARD_SIM = "ward-sim-1";
const WARD_MON = "ward-mon-1";

const PATIENT_ROW = {
  patient_id: "p1",
  label: "Patient A - healthy stent",
  procedure_id: "proc-1",
  vessel_id: "v1",
  vessel_name: "LAD segment 1",
  baseline_radius_mm: 2.0,
  baseline_length_mm: 40.0,
  lesion_severity_pct: 70,
  stent_model: "DES 3.0x18mm",
  stent_effectiveness: 0.9,
  stent_deployment_state: "deployed",
  progression_final_effectiveness: null,
  progression_duration_s: null,
  progression_shape: null,
  residual_stenosis_pct: 10,
  comparison_status: "within healthy range",
  pressure_drop_ratio: 1.02,
  monitorable: true,
  not_monitorable_reason: null,
};

const REQUEST: WardAttachRequest = {
  patientId: "p1",
  monitoringSessionId: WARD_MON,
  simulationSessionId: WARD_SIM,
  label: "Patient A - healthy stent",
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function wardMonitoringSession() {
  return {
    session_id: WARD_MON,
    patient_id: "p1",
    procedure_id: "proc-1",
    vessel_id: "v1",
    simulation_session_id: WARD_SIM,
    scenario_id: null,
    status: "running",
    started_at: "t",
    ended_at: null,
    created_at: "t",
    updated_at: "t",
    ws_url: `/simulation/${WARD_SIM}/stream`,
  };
}

/** Routes every REST call the panel makes. Anything else answers 404 so unexpected calls are visible in the log. */
function installFetch(): string[] {
  const calls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      const path = url.replace(/^https?:\/\/[^/]+/, "");
      calls.push(`${method} ${path}`);
      if (path === "/ml/models") return Promise.resolve(jsonResponse({ models: [] }));
      if (path === "/monitoring/patient-overview") return Promise.resolve(jsonResponse({ patients: [PATIENT_ROW] }));
      if (path === "/patients/p1") {
        return Promise.resolve(
          jsonResponse({ patient_id: "p1", label: PATIENT_ROW.label, age_years: null, sex: null, notes: null, created_at: "t", updated_at: "t" })
        );
      }
      if (path === "/procedures/proc-1") {
        return Promise.resolve(
          jsonResponse({
            procedure_id: "proc-1",
            patient_id: "p1",
            procedure_type: "PCI",
            performed_at: "2026-10-01T09:00:00+00:00",
            target_vessel: "LAD",
            status: "completed",
            notes: null,
            created_at: "t",
            updated_at: "t",
          })
        );
      }
      if (path === `/monitoring/sessions/${WARD_MON}`) return Promise.resolve(jsonResponse(wardMonitoringSession()));
      if (path === `/monitoring/sessions/${WARD_MON}/events`) return Promise.resolve(jsonResponse({ events: [] }));
      // A patient's own analysis, started from the list (used by the refusal test only).
      if (path === "/monitoring/sessions" && method === "POST") {
        return Promise.resolve(jsonResponse({ ...wardMonitoringSession(), session_id: "own-mon", simulation_session_id: null, ws_url: null, status: "created" }));
      }
      if (path === "/monitoring/sessions/own-mon/start") {
        return Promise.resolve(
          jsonResponse({ ...wardMonitoringSession(), session_id: "own-mon", simulation_session_id: "own-sim", ws_url: "/simulation/own-sim/stream" })
        );
      }
      return Promise.resolve(jsonResponse({ detail: "not found in this test" }, 404));
    })
  );
  return calls;
}

describe("SimulationPanel attached to a ward session", () => {
  beforeEach(() => {
    MockWebSocket.reset();
    vi.stubGlobal("WebSocket", MockWebSocket);
    MockResizeObserver.reset();
    vi.stubGlobal("ResizeObserver", MockResizeObserver);
    const { ctx } = createMockCanvasContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
    // jsdom does not implement scrollTo; opening an analysis calls it.
    vi.stubGlobal("scrollTo", vi.fn());
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  async function attach() {
    const onHandled = vi.fn();
    const view = render(<SimulationPanel attachRequest={REQUEST} onAttachHandled={onHandled} />);
    await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe(WARD_SIM));
    return { ...view, onHandled };
  }

  it("connects to the ward's existing simulation stream without creating or starting anything", async () => {
    const calls = installFetch();
    const { onHandled } = await attach();

    expect(MockWebSocket.latest().url).toContain(`/simulation/${WARD_SIM}/stream`);
    expect(onHandled).toHaveBeenCalledOnce();
    expect(calls.some((c) => c.startsWith("POST /monitoring/sessions"))).toBe(false);
    expect(calls.some((c) => c.includes("/simulation/start"))).toBe(false);
    expect(screen.getByTestId("monitor-header-ward-note").textContent).toContain("Monitored by the ward");
  });

  it("disables Stop, Pause and Resume while the ward owns the session", async () => {
    installFetch();
    await attach();
    expect((screen.getByRole("button", { name: "Stop" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Pause" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Resume" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("leaving with All patients detaches: the socket closes and no stop is sent to the ward", async () => {
    const calls = installFetch();
    await attach();
    act(() => MockWebSocket.latest().emitOpen());
    const socket = MockWebSocket.latest();

    fireEvent.click(screen.getByTestId("back-to-patients"));

    expect(screen.getByTestId("patients-view")).toBeTruthy();
    expect(socket.readyState).toBe(MockWebSocket.CLOSED);
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(calls.some((c) => c.includes("/stop"))).toBe(false);
  });

  it("refuses to attach while another analysis is running, and says so", async () => {
    installFetch();
    const onHandled = vi.fn();
    const { rerender } = render(<SimulationPanel attachRequest={null} onAttachHandled={onHandled} />);
    await waitFor(() => expect(screen.getByTestId("patient-row-p1")).toBeTruthy());
    fireEvent.click(screen.getByTestId("patient-row-p1"));
    await waitFor(() => expect(screen.getByTestId("session-id")).toBeTruthy());

    rerender(<SimulationPanel attachRequest={{ ...REQUEST, patientId: "p1" }} onAttachHandled={onHandled} />);
    await waitFor(() => expect(screen.getByRole("alert").textContent).toContain("Stop the current analysis"));
    expect(onHandled).toHaveBeenCalled();
  });
});
