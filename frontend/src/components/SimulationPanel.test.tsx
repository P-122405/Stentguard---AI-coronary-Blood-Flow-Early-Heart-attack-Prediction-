/**
 * Integration tests for the patient-first monitoring dashboard
 * (`SimulationPanel`, monitoring redesign), using a mocked `fetch` for
 * every REST call and `MockWebSocket` for the stream -- no real backend.
 *
 * Two views: the patient list, and a per-patient analysis view that
 * clicking a card opens. Clicking a monitorable patient starts monitoring
 * straight away (no separate Start click); a patient that cannot be
 * monitored opens with the reason and Start disabled. Covered here: no
 * scenario dropdown, list -> analysis -> back, auto-start with
 * vessel_id-only session creation, continuous running past the old 10 s
 * end, the side-by-side stented patient / healthy reference columns and
 * their live readings, the Comparison panel and clock, patient/reference
 * chart series, and everything the earlier suites covered (connect,
 * running, frame display, ML unavailable, STATUS band, header,
 * pause/resume, stop, stream end, 4404, restart, vessel canvas + stent
 * status, metrics charts + one metrics fetch, history across sessions,
 * ML panel states, one WebSocket, MonitoringSession reconciliation,
 * start failure, Add patient section).
 */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createMockCanvasContext, MockResizeObserver } from "../testUtils/mockCanvasContext";
import { MockWebSocket } from "../testUtils/mockWebSocket";
import { comparisonFor } from "../testUtils/comparisonFixtures";
import { SimulationPanel } from "./SimulationPanel";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const TEST_DISCLAIMER =
  "Not a medical device. This is a synthetic, physics-simulator-trained " +
  "classification signal, never a diagnosis. Confidence is a model " +
  "confidence signal, never a diagnostic probability or a claim of " +
  "medical certainty.";

const PATIENT_ROW = {
  patient_id: "p1",
  label: "Patient C - under-expanded stent",
  procedure_id: "proc-1",
  vessel_id: "v1",
  vessel_name: "LAD segment 1",
  baseline_radius_mm: 2.0,
  baseline_length_mm: 40.0,
  lesion_severity_pct: 80,
  stent_model: "DES 3.0x18mm (under-expanded)",
  stent_effectiveness: 0.6,
  stent_deployment_state: "deployed",
  progression_final_effectiveness: null,
  progression_duration_s: null,
  progression_shape: null,
  residual_stenosis_pct: 32,
  comparison_status: "deviating",
  pressure_drop_ratio: 1.5515,
  monitorable: true,
  not_monitorable_reason: null,
};

const NOT_MONITORABLE_ROW = {
  ...PATIENT_ROW,
  patient_id: "p2",
  label: "Planned stent only",
  vessel_id: "v2",
  stent_deployment_state: "planned",
  progression_final_effectiveness: null,
  progression_duration_s: null,
  progression_shape: null,
  residual_stenosis_pct: null,
  comparison_status: null,
  pressure_drop_ratio: null,
  monitorable: false,
  not_monitorable_reason: "No deployed stent recorded for this vessel -- monitoring compares a stented vessel.",
};

function monitoringSession(status: string, simId: string | null) {
  return {
    session_id: "mon-1",
    patient_id: "p1",
    procedure_id: "proc-1",
    vessel_id: "v1",
    simulation_session_id: simId,
    scenario_id: null,
    status,
    started_at: status === "created" ? null : "t",
    ended_at: status === "stopped" ? "t" : null,
    created_at: "t",
    updated_at: "t",
    ws_url: simId ? `/simulation/${simId}/stream` : null,
  };
}

const METRICS = {
  scenario_id: "clinical-vessel-v1",
  status: "running",
  mean_flow: 4.2,
  peak_flow: 5.1,
  min_flow: 3.0,
  mean_pressure: 112.5,
  min_pressure: 95.0,
  max_pressure: 121.3,
  mean_velocity_baseline: 0.42,
  peak_velocity_baseline: 0.81,
  mean_velocity_stenosis: 1.65,
  peak_velocity_stenosis: 2.31,
  mean_pressure_drop: 17.5,
  max_pressure_drop: 22.0,
  mean_pressure_drop_baseline: 4.5,
  mean_pressure_drop_stenosis_extra: 13.0,
  stenosis_percentage: 32,
  resistance_total_pa_s_m3: 987.654,
  units: { time: "s", flow: "mL/s", pressure: "mmHg", pressure_drop: "mmHg", velocity: "m/s" },
};

const GEOMETRY_POINTS = [
  { s_frac: 0, upper_x_mm: 0, upper_y_mm: 2, lower_x_mm: 0, lower_y_mm: -2 },
  { s_frac: 0.5, upper_x_mm: 20, upper_y_mm: 1.36, lower_x_mm: 20, lower_y_mm: -1.36 },
  { s_frac: 1, upper_x_mm: 40, upper_y_mm: 2, lower_x_mm: 40, lower_y_mm: -2 },
];

function frame(t: number, overrides: Record<string, unknown> = {}) {
  return {
    t,
    pressure: { proximal: 60.52, distal: 60.0 },
    flow: { proximal: 2.8, distal: 2.8 },
    geometry: { baseline_radius_mm: 2.0, effective_radius_mm: 1.36, vessel_length_mm: 40, stenosis_length_mm: 6 },
    ml_prediction: null,
    ml_available: true,
    vessel_geometry: {
      points: GEOMETRY_POINTS,
      stenosis_s_start_frac: 0.4,
      stenosis_s_end_frac: 0.6,
      stent_present: true,
      stent_effectiveness: 0.6,
    },
    velocity: { baseline_m_s: 0.223, stenosis_m_s: 0.482 },
    reference: {
      label: "Healthy reference (simulated)",
      pressure: { proximal: 60.34, distal: 60.0 },
      flow: { proximal: 2.8, distal: 2.8 },
      velocity: { baseline_m_s: 0.223, stenosis_m_s: 0.223 },
      geometry: { baseline_radius_mm: 2.0, effective_radius_mm: 2.0, vessel_length_mm: 40, stenosis_length_mm: 6 },
      vessel_geometry: {
        points: GEOMETRY_POINTS.map((p) => ({ ...p, upper_y_mm: 2, lower_y_mm: -2 })),
        stenosis_s_start_frac: null,
        stenosis_s_end_frac: null,
        stent_present: false,
        stent_effectiveness: null,
      },
    },
    comparison: {
      ...comparisonFor("C", { ml_flow_state: null, ml_confidence: null, ml_agrees_with_status: null }),
      pressure_difference_mmhg: 0.18,
      pressure_difference_pct: 0.3,
      flow_difference_ml_s: 0,
      flow_difference_pct: 0,
      patient_pressure_drop_mmhg: 0.524,
      reference_pressure_drop_mmhg: 0.338,
      pressure_drop_ratio: 1.55,
      ml_flow_state: null,
      ml_confidence: null,
      status: "deviating",
    },
    ml_window_index: null,
    ...overrides,
  };
}

interface FetchLog {
  createBodies: unknown[];
  startCount: number;
}

function installFetch(
  options: { patients?: unknown[]; failStart?: boolean; failMonitoringStop?: boolean; patientMissing?: boolean } = {}
): FetchLog {
  const log: FetchLog = { createBodies: [], startCount: 0 };
  const patients = options.patients ?? [PATIENT_ROW, NOT_MONITORABLE_ROW];
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = init?.method ?? "GET";
      if (url.endsWith("/ml/models")) {
        return Promise.resolve(
          jsonResponse({
            models: [
              {
                model_version: "random_forest_v1",
                model_type: "random_forest",
                dataset_version: "0.1.0",
                class_labels: ["healthy", "mild", "moderate", "severe"],
                feature_names: ["flow_mean"],
                n_features: 17,
                hyperparameters: {},
                final_test_metrics: {},
                software_versions: {},
                created_at: "2026-08-23T00:00:00Z",
              },
            ],
          })
        );
      }
      if (url.endsWith("/monitoring/patient-overview")) return Promise.resolve(jsonResponse({ patients }));
      if (url.endsWith("/patients") && method === "GET") return Promise.resolve(jsonResponse({ patients: [] }));
      if (url.endsWith("/patients/p1") && options.patientMissing) {
        return Promise.resolve(jsonResponse({ detail: "Patient not found" }, 404));
      }
      if (url.endsWith("/patients/p1")) {
        return Promise.resolve(
          jsonResponse({
            patient_id: "p1",
            label: PATIENT_ROW.label,
            age_years: null,
            sex: null,
            notes: "stentguard-demo-seed",
            created_at: "t",
            updated_at: "t",
          })
        );
      }
      if (url.endsWith("/procedures/proc-1")) {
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
      if (/\/vessels\/v\d\/state$/.test(url)) {
        return Promise.resolve(
          jsonResponse({
            vessel: {
              vessel_id: "v1",
              patient_id: "p1",
              procedure_id: "proc-1",
              name: "LAD segment 1",
              vessel_type: null,
              baseline_radius_mm: 2.0,
              baseline_length_mm: 40.0,
              created_at: "t",
              updated_at: "t",
            },
            lesions: [],
            stents: [],
          })
        );
      }
      if (url.endsWith("/monitoring/sessions") && method === "POST") {
        log.createBodies.push(JSON.parse(String(init?.body)));
        return Promise.resolve(jsonResponse(monitoringSession("created", null)));
      }
      if (url.endsWith("/monitoring/sessions/mon-1/start")) {
        if (options.failStart) {
          return Promise.resolve(jsonResponse({ detail: "session mon-1 is 'running', not 'created'" }, 409));
        }
        log.startCount += 1;
        return Promise.resolve(jsonResponse(monitoringSession("running", `session-${log.startCount}`)));
      }
      if (url.endsWith("/monitoring/sessions/mon-1/stop")) {
        if (options.failMonitoringStop) {
          return Promise.resolve(jsonResponse({ detail: "session mon-1 is 'stopped', not 'running'" }, 409));
        }
        return Promise.resolve(jsonResponse(monitoringSession("stopped", `session-${log.startCount}`)));
      }
      if (url.endsWith("/monitoring/sessions/mon-1") && method === "GET") {
        return Promise.resolve(jsonResponse(monitoringSession("stopped", `session-${log.startCount}`)));
      }
      if (url.endsWith("/monitoring/sessions/mon-1/events")) return Promise.resolve(jsonResponse({ events: [] }));
      if (/\/metrics\/[^/]+$/.test(url)) {
        return Promise.resolve(jsonResponse({ ...METRICS, session_id: url.split("/").pop() }));
      }
      if (url.includes("/simulation/") && url.endsWith("/stop")) {
        return Promise.resolve(jsonResponse({ session_id: url.split("/").slice(-2)[0], status: "stopped" }));
      }
      return Promise.reject(new Error(`unexpected fetch in test: ${method} ${url}`));
    })
  );
  return log;
}

function fetchCalls(): string[] {
  return (fetch as ReturnType<typeof vi.fn>).mock.calls.map(([u]) => String(u));
}

// jsdom does not implement scrolling; opening a patient calls window.scrollTo(top).
window.scrollTo = vi.fn() as unknown as typeof window.scrollTo;

/** The run state, read from the header controls: Pause is enabled only while running. */
function expectRunning() {
  expect((screen.getByRole("button", { name: "Pause" }) as HTMLButtonElement).disabled).toBe(false);
}

/** Resume is enabled only while paused. */
function expectPaused() {
  expect((screen.getByRole("button", { name: "Resume" }) as HTMLButtonElement).disabled).toBe(false);
}

describe("SimulationPanel (patient-first monitoring dashboard)", () => {
  beforeEach(() => {
    MockWebSocket.reset();
    vi.stubGlobal("WebSocket", MockWebSocket);
    MockResizeObserver.reset();
    vi.stubGlobal("ResizeObserver", MockResizeObserver);
    const { ctx } = createMockCanvasContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  async function renderAndSelect(patientId = "p1") {
    render(<SimulationPanel />);
    await waitFor(() => expect(screen.getByTestId(`patient-row-${patientId}`)).toBeTruthy());
    fireEvent.click(screen.getByTestId(`patient-row-${patientId}`));
  }

  /** Clicking a monitorable card opens the analysis view and starts monitoring by itself. */
  async function startSession(expectedSessionId = "session-1") {
    await renderAndSelect();
    await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe(expectedSessionId));
  }

  function openAndSend(f: unknown) {
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage(f);
    });
  }

  // ---- the redesign itself --------------------------------------------------

  it("has no scenario dropdown and never fetches /scenarios", async () => {
    installFetch();
    render(<SimulationPanel />);
    await waitFor(() => expect(screen.getByTestId("patient-row-p1")).toBeTruthy());
    expect(screen.queryByLabelText("Scenario")).toBeNull();
    expect(screen.queryByRole("button", { name: "Start" })).toBeNull();
    expect(fetchCalls().some((u) => u.endsWith("/scenarios"))).toBe(false);
  });

  it("lists patients with vessel, stent model, effectiveness and narrowing after stent", async () => {
    installFetch();
    render(<SimulationPanel />);
    const row = await screen.findByTestId("patient-row-p1");
    expect(row.textContent).toContain("Patient C - under-expanded stent");
    expect(row.textContent).toContain("LAD segment 1");
    expect(row.textContent).toContain("DES 3.0x18mm (under-expanded)");
    expect(row.textContent).toContain("0.60");
    expect(row.textContent).toContain("Narrowing after stent");
  });

  it("opens on the patient list: no analysis view and no Start button until a card is clicked", async () => {
    installFetch();
    render(<SimulationPanel />);
    await screen.findByTestId("patient-row-p1");
    expect(screen.getByTestId("patients-view")).toBeTruthy();
    expect(screen.queryByTestId("analysis-view")).toBeNull();
    expect(screen.queryByRole("button", { name: "Start Monitoring" })).toBeNull();
    expect(screen.queryByTestId("side-by-side")).toBeNull();
    expect(MockWebSocket.instances).toHaveLength(0);
  });

  it("clicking a monitorable card opens that patient's analysis view and starts monitoring without a Start click", async () => {
    const log = installFetch();
    await renderAndSelect();
    expect(screen.getByTestId("analysis-view")).toBeTruthy();
    expect(screen.queryByTestId("patients-view")).toBeNull();
    expect(screen.getByTestId("monitor-header-patient-name").textContent).toBe("Patient C - under-expanded stent");
    await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe("session-1"));
    expect(log.createBodies).toEqual([{ patient_id: "p1", procedure_id: "proc-1", vessel_id: "v1" }]);
    expect(MockWebSocket.instances).toHaveLength(1);
  });
  it("opens a patient without a deployed stent with the backend's reason and Start disabled, starting nothing", async () => {
    const log = installFetch();
    await renderAndSelect("p2");
    expect(screen.getByTestId("analysis-view")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Start Monitoring" }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByTestId("start-blocked-reason").textContent).toMatch(/No deployed stent/);
    expect(log.createBodies).toEqual([]);
    expect(MockWebSocket.instances).toHaveLength(0);
  });

  it("marks a patient without a deployed stent on its card", async () => {
    installFetch();
    render(<SimulationPanel />);
    await screen.findByTestId("patient-row-p2");
    expect(within(screen.getByTestId("patient-row-p2")).getByTestId("patient-not-monitorable")).toBeTruthy();
  });
  it("shows how to seed patients when the list is empty", async () => {
    installFetch({ patients: [] });
    render(<SimulationPanel />);
    expect((await screen.findByTestId("patient-list-empty")).textContent).toContain("seed_demo_patients.py");
  });

  it("selecting a patient loads their record into the header and CLINICAL STATUS section", async () => {
    installFetch();
    await renderAndSelect();
    expect(screen.getByTestId("monitor-header-patient-name").textContent).toBe("Patient C - under-expanded stent");
    const clinicalStatus = screen.getByTestId("clinical-status-section");
    await waitFor(() => expect(within(clinicalStatus).getByTestId("patient-label").textContent).toBe(PATIENT_ROW.label));
    await waitFor(() => expect(within(clinicalStatus).getByTestId("vessel-name").textContent).toBe("LAD segment 1"));
  });

  it("opening a patient creates a vessel-linked MonitoringSession (vessel_id, never scenario_id) and connects to its stream", async () => {
    const log = installFetch();
    await startSession();
    expect(log.createBodies).toEqual([{ patient_id: "p1", procedure_id: "proc-1", vessel_id: "v1" }]);
    expect(MockWebSocket.latest().url).toBe("ws://localhost:8000/simulation/session-1/stream");
    expect(screen.getByTestId("monitor-header-status").textContent).toContain("Connecting...");
    await waitFor(() => expect(screen.getByTestId("monitoring-session-id").textContent).toBe("mon-1"));
    expect(screen.getByTestId("monitor-header-monitoring-status").textContent).toBe("Running");
  });
  it("All patients stops the running analysis, stops the MonitoringSession, and returns to the list", async () => {
    installFetch();
    await startSession();
    act(() => MockWebSocket.latest().emitOpen());
    const socket = MockWebSocket.latest();
    fireEvent.click(screen.getByTestId("back-to-patients"));
    expect(screen.getByTestId("patients-view")).toBeTruthy();
    await waitFor(() => expect(socket.readyState).toBe(MockWebSocket.CLOSED));
    expect(fetchCalls().some((u) => u.endsWith("/simulation/session-1/stop"))).toBe(true);
    await waitFor(() => expect(fetchCalls().some((u) => u.endsWith("/monitoring/sessions/mon-1/stop"))).toBe(true));
    expect(screen.queryByTestId("monitor-header")).toBeNull();
  });

  it("can open another patient after going back", async () => {
    installFetch();
    await startSession();
    act(() => MockWebSocket.latest().emitOpen());
    fireEvent.click(screen.getByTestId("back-to-patients"));
    await waitFor(() => expect((screen.getByTestId("patient-row-p2") as HTMLButtonElement).disabled).toBe(false));
    fireEvent.click(screen.getByTestId("patient-row-p2"));
    expect(screen.getByTestId("monitor-header-patient-name").textContent).toBe("Planned stent only");
  });

  it("runs continuously: keeps streaming far past the old 10-second end, with no stop issued", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(5.0));
    for (const t of [9.98, 10.02, 12.0, 65.0, 130.4]) {
      act(() => MockWebSocket.latest().emitMessage(frame(t)));
    }
    await waitFor(() => expect(screen.getByTestId("monitor-header-clock").textContent).toBe("02:10"));
    expectRunning();
    expect(MockWebSocket.latest().readyState).not.toBe(MockWebSocket.CLOSED);
    expect(fetchCalls().some((u) => u.endsWith("/stop"))).toBe(false);
  });
  it("shows the Comparison panel's differences once, with the overall status only in the header and a running clock", async () => {
    installFetch();
    await startSession();
    expect(screen.getByTestId("comparison-empty")).toBeTruthy();
    openAndSend(frame(65.4));
    await waitFor(() => expect(screen.getByTestId("monitor-header-status").textContent).toContain("deviating"));
    // The overall status is shown once, by the header badge; the panel does not repeat it.
    expect(screen.queryByTestId("comparison-status")).toBeNull();
    expect(screen.queryByTestId("comparison-sentence")).toBeNull();
    expect(screen.getByTestId("comparison-pressure-diff").textContent).toBe("+0.18 mmHg (+0.30%)");
    expect(screen.getByTestId("comparison-flow-diff").textContent).toBe("0.00 mL/s (0.00%)");
    // The pressure-drop ratio is a difference-table entry; the charts carry the raw pressure drops.
    expect(screen.getByTestId("comparison-row-pressure-drop").textContent).toMatch(/\d\.\d{2}x$/);
    expect(screen.getByTestId("monitor-header-clock").textContent).toBe("01:05");
  });

  it("stacks the stented patient above the labelled healthy reference, at one shared scale", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(1.0));
    const sideBySide = screen.getByTestId("side-by-side");
    const patientColumn = within(sideBySide).getByTestId("patient-column");
    const referenceColumn = within(sideBySide).getByTestId("reference-column");
    expect(patientColumn.parentElement).toBe(referenceColumn.parentElement);
    expect(patientColumn.parentElement?.className).toBe("side-by-side-stack");
    expect(patientColumn.compareDocumentPosition(referenceColumn) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(patientColumn).getByTestId("vessel-canvas-title").textContent).toBe(
      "Stented patient -- Patient C - under-expanded stent"
    );
    expect(within(referenceColumn).getByTestId("reference-vessel-canvas-title").textContent).toBe(
      "Healthy reference (simulated)"
    );
    await waitFor(() => expect(screen.getByTestId("reference-vessel-canvas-summary").textContent).toContain("60.3 mmHg"));
    expect(screen.getByTestId("reference-vessel-canvas-stent-status").textContent).toBe("Stent: not present");
    expect(screen.getByTestId("stent-status").textContent).toBe("Stent: present");
    // Each column: live readings first, then the vessel, so the two rows of numbers line up.
    for (const [column, readings, canvas] of [
      [patientColumn, "patient-readings", "vessel-canvas"],
      [referenceColumn, "reference-readings", "reference-vessel-canvas"],
    ] as const) {
      const r = within(column).getByTestId(readings);
      const c = within(column).getByTestId(canvas);
      expect(r.compareDocumentPosition(c) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    }
  });

  it("shows each column's live readings from the stream: patient values left, reference values right", async () => {
    installFetch();
    await startSession();
    expect(screen.getByTestId("patient-readings-pressure").textContent).toBe("-- mmHg");
    openAndSend(frame(1.0));
    await waitFor(() => expect(screen.getByTestId("patient-readings-pressure").textContent).toBe("60.52 mmHg"));
    expect(screen.getByTestId("reference-readings-pressure").textContent).toBe("60.34 mmHg");
    expect(screen.getByTestId("patient-readings-pressure-drop").textContent).toBe("0.524 mmHg");
    expect(screen.getByTestId("reference-readings-pressure-drop").textContent).toBe("0.338 mmHg");
    expect(screen.getByTestId("patient-readings-flow").textContent).toBe("2.80 mL/s");
    expect(screen.getByTestId("reference-readings-flow").textContent).toBe("2.80 mL/s");
    expect(screen.getByTestId("patient-readings-velocity").textContent).toBe("0.482 m/s");
    expect(screen.getByTestId("reference-readings-velocity").textContent).toBe("0.223 m/s");
  });
  it("plots patient (solid) and healthy reference (dashed) on the comparison charts, and flow as one line", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(1.0));
    await waitFor(() => expect(screen.getByTestId("pressure-chart")).toBeTruthy());
    for (const chart of ["pressure-drop-chart", "velocity-chart", "pressure-chart"]) {
      expect(screen.getByTestId(`${chart}-line-patient`).getAttribute("stroke-dasharray")).toBeNull();
      expect(screen.getByTestId(`${chart}-line-reference`).getAttribute("stroke-dasharray")).toBeTruthy();
      expect(screen.getByTestId(`${chart}-legend-reference`).textContent).toContain("Healthy reference (simulated)");
    }
    expect(screen.getByTestId("deviation-chart")).toBeTruthy();
    expect(screen.getByTestId("flow-chart").querySelectorAll("polyline")).toHaveLength(1);
  });

  it("raises a dismissible alert banner at the top of the monitor when the status changes level", async () => {
    installFetch();
    await startSession();
    const progression = {
      label: "Simulated progression (time-compressed, synthetic)",
      effectiveness: 0.38,
      residual_stenosis_pct: 49.6,
      fraction_complete: 0.78,
      active: true,
      start_effectiveness: 0.85,
      final_effectiveness: 0.25,
      duration_s: 180,
      shape: "sigmoid",
    };
    openAndSend(frame(100.36, { comparison: { ...comparisonFor("C"), progression } }));
    await waitFor(() => expect(screen.getByTestId("comparison-progression")).toBeTruthy());
    expect(screen.queryByTestId("alert-banner")).toBeNull(); // the first status is not a change
    expect(screen.getByTestId("vessel-progression-label").textContent).toBe(
      "Simulated progression (time-compressed, synthetic): narrowing 49.6% and tightening"
    );

    act(() => {
      MockWebSocket.latest().emitMessage(
        frame(100.4, {
          comparison: {
            ...comparisonFor("D"),
            progression: { ...progression, residual_stenosis_pct: 50.1, effectiveness: 0.374 },
          },
        })
      );
    });
    const banner = await screen.findByTestId("alert-banner");
    expect(banner.getAttribute("role")).toBe("alert");
    expect(banner.getAttribute("data-level")).toBe("significant");
    expect(banner.textContent).toContain("Status changed from deviating to significantly deviating");
    expect(banner.textContent).toContain("(100.40 s)");
    // Directly under the patient header.
    const header = screen.getByTestId("monitor-header");
    expect(header.compareDocumentPosition(banner) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(header.nextElementSibling?.contains(banner)).toBe(true);
    expect(screen.getByTestId("deviation-chart-status-marker").textContent).toContain("significantly deviating");

    fireEvent.click(screen.getByRole("button", { name: "Dismiss alert: status changed to significantly deviating" }));
    expect(screen.queryByTestId("alert-banner")).toBeNull();
  });

  it("annotates the minimum lumen diameter on both vessels and the narrowing on the patient's", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(1.0));
    await waitFor(() => expect(screen.getByTestId("vessel-canvas-annotation")).toBeTruthy());
    expect(screen.getByTestId("vessel-canvas-annotation").textContent).toBe(
      "Min. lumen diameter 2.72 mm (32% narrowing)"
    );
    expect(screen.getByTestId("reference-vessel-canvas-annotation").textContent).toBe("Min. lumen diameter 4.00 mm");
  });

  // ---- carried over from the pre-redesign suite -----------------------------

  it("reaches running once the socket opens", async () => {
    installFetch();
    await startSession();
    act(() => MockWebSocket.latest().emitOpen());
    expectRunning();
  });

  it("shows a received StreamFrame in the minimal stream display", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(1.25, { ml_prediction: { flow_state: "moderate", confidence: 0.82, disclaimer: TEST_DISCLAIMER } }));
    await waitFor(() => expect(screen.getByTestId("latest-frame")).toBeTruthy());
    expect(screen.getByTestId("ml-prediction").textContent).toBe("moderate (confidence 0.82)");
  });

  it("a frame with ml_available=false renders 'ML unavailable', not a fake prediction", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(1.25, { ml_available: false }));
    await waitFor(() => expect(screen.getByTestId("ml-unavailable")).toBeTruthy());
    expect(screen.getByTestId("vessel-summary").textContent).toContain("60.5 mmHg");
    expect(screen.getByTestId("ml-unavailable").textContent).toMatch(/ML unavailable/);
    expect(screen.queryByTestId("monitor-status-band")).toBeNull();
  });

  it("no separate status band: the ML panel shows warming up, then the real prediction, and the header holds the run state", async () => {
    installFetch();
    render(<SimulationPanel />);
    await screen.findByTestId("patient-row-p1");
    expect(screen.queryByTestId("monitor-status-band")).toBeNull();
    fireEvent.click(screen.getByTestId("patient-row-p1"));
    await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe("session-1"));
    act(() => MockWebSocket.latest().emitOpen());
    expect(screen.getByTestId("ml-warmup").textContent).toMatch(/warming up/i);
    expect(screen.queryByTestId("ml-flow-state")).toBeNull();
    expectRunning();
    act(() =>
      MockWebSocket.latest().emitMessage(
        frame(4.0, { ml_prediction: { flow_state: "mild", confidence: 0.9, disclaimer: TEST_DISCLAIMER } })
      )
    );
    await waitFor(() => expect(screen.getByTestId("ml-flow-state").textContent).toBe("mild"));
    expect(screen.queryByTestId("ml-warmup")).toBeNull();
    expect(screen.queryByTestId("monitor-status-band")).toBeNull();
  });
  it("shows no monitoring header on the patient list", async () => {
    installFetch();
    render(<SimulationPanel />);
    await screen.findByTestId("patient-row-p1");
    // The patient list has no header of its own; the header appears once a patient is open.
    expect(screen.queryByTestId("monitor-header")).toBeNull();
  });

  it("pause and resume send the exact control payloads and toggle correctly", async () => {
    installFetch();
    await startSession();
    act(() => MockWebSocket.latest().emitOpen());
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(MockWebSocket.latest().sent).toEqual([JSON.stringify({ action: "pause" })]);
    expectPaused();
    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(MockWebSocket.latest().sent).toEqual([
      JSON.stringify({ action: "pause" }),
      JSON.stringify({ action: "resume" }),
    ]);
    expectRunning();
  });

  it("Stop ends the simulation session, disconnects the stream, and stops the MonitoringSession", async () => {
    installFetch();
    await startSession();
    act(() => MockWebSocket.latest().emitOpen());
    const socket = MockWebSocket.latest();
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(screen.queryByTestId("session-id")).toBeNull());
    expect(socket.readyState).toBe(MockWebSocket.CLOSED);
    expect((screen.getByRole("button", { name: "Pause" }) as HTMLButtonElement).disabled).toBe(true);
    await waitFor(() => expect(screen.getByTestId("monitoring-status").textContent).toBe("Stopped"));
  });

  it("if the backend already stopped the MonitoringSession, re-reads it instead of leaving it stale", async () => {
    installFetch({ failMonitoringStop: true });
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitClose(1000, "", true);
    });
    await waitFor(() => expect(screen.getByTestId("monitoring-status").textContent).toBe("Stopped"));
    expect(fetchCalls().some((u) => u.endsWith("/monitoring/sessions/mon-1"))).toBe(true);
  });

  it("a server-side stream end reaches stopped and clears the session", async () => {
    installFetch();
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitClose(1000, "", true);
    });
    await waitFor(() => expect(screen.queryByTestId("session-id")).toBeNull());
    expect((screen.getByRole("button", { name: "Pause" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Resume" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("maps an unknown-session close (4404) to a safe error status and message", async () => {
    installFetch();
    await startSession();
    act(() => MockWebSocket.latest().emitClose(4404, "unknown session id", false));
    await waitFor(() => expect(screen.getAllByRole("alert").length).toBeGreaterThan(0));
    for (const alert of screen.getAllByRole("alert")) {
      // The alert carries the safe message (and, here, a Reconnect button); never a raw error.
      expect(alert.textContent).toContain("This simulation session no longer exists.");
    }
  });

  it("surfaces an alert and never fabricates a session if starting the MonitoringSession fails", async () => {
    installFetch({ failStart: true });
    await renderAndSelect();
    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/not 'created'/));
    expect(MockWebSocket.instances).toHaveLength(0);
    expect((screen.getByRole("button", { name: "Start Monitoring" }) as HTMLButtonElement).disabled).toBe(false);
  });
  it("allows monitoring again after the previous session stopped, with fresh chart history", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(1.0));
    await waitFor(() => expect(screen.getByTestId("pressure-chart")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(screen.queryByTestId("session-id")).toBeNull());
    // Stopped: chart history and derived metrics are retained.
    expect(screen.getByTestId("pressure-chart")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Start Monitoring" }));
    await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe("session-2"));
    expect(MockWebSocket.instances).toHaveLength(2);
    expect(screen.getByTestId("metrics-empty")).toBeTruthy();
  });

  it("shows the idle vessel visualizations for a patient whose analysis has not started", async () => {
    installFetch();
    await renderAndSelect("p2");
    expect(screen.getByTestId("vessel-summary").textContent).toMatch(/No simulation data yet/);
    expect(screen.getByTestId("reference-vessel-canvas-summary").textContent).toMatch(/No simulation data yet/);
  });
  it("passes the real frame to the patient VesselCanvas, including the canonical stent status", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(1.0));
    await waitFor(() => expect(screen.getByTestId("vessel-summary").textContent).toContain("60.5 mmHg"));
    expect(screen.getByTestId("vessel-summary").textContent).toContain("1.36 mm");
    expect(screen.getByTestId("stent-status").textContent).toBe("Stent: present");
  });

  it("controls keep working with the visualizations mounted, and the canvases go idle after stop", async () => {
    installFetch();
    await startSession();
    act(() => MockWebSocket.latest().emitOpen());
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expectPaused();
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(screen.queryByTestId("session-id")).toBeNull());
    expect(screen.getByTestId("vessel-summary").textContent).toMatch(/No simulation data yet/);
  });

  it("shows the empty metrics state before monitoring starts", async () => {
    installFetch();
    await renderAndSelect("p2");
    expect(screen.getByTestId("metrics-empty").textContent).toMatch(/No simulation data yet/);
  });
  it("appends received frames to the charts and fetches GET /metrics/{session_id} once", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(1.0));
    await waitFor(() => expect(screen.getByTestId("pressure-chart")).toBeTruthy());
    act(() => MockWebSocket.latest().emitMessage(frame(1.04, { pressure: { proximal: 60.6, distal: 60.0 } })));
    const line = screen.getByTestId("pressure-chart-line-patient");
    expect((line.getAttribute("points") ?? "").split(" ")).toHaveLength(2);
    await waitFor(() => expect(screen.getByTestId("derived-metrics").textContent).toContain("0.420 m/s"));
    expect(fetchCalls().filter((u) => /\/metrics\//.test(u))).toHaveLength(1);
  });

  it("shows the ML panel idle before monitoring starts", async () => {
    installFetch();
    await renderAndSelect("p2");
    expect(screen.getByTestId("ml-idle")).toBeTruthy();
  });
  it("shows warmup, then the real ml_prediction from the stream, then the real model version", async () => {
    installFetch();
    await startSession();
    act(() => MockWebSocket.latest().emitOpen());
    expect(screen.getByTestId("ml-warmup")).toBeTruthy();
    act(() =>
      MockWebSocket.latest().emitMessage(
        frame(4.0, { ml_prediction: { flow_state: "mild", confidence: 0.82, disclaimer: TEST_DISCLAIMER } })
      )
    );
    await waitFor(() => expect(screen.getByTestId("ml-flow-state").textContent).toBe("mild"));
    expect(screen.getByTestId("ml-confidence").textContent).toBe("82.0%");
    await waitFor(() => expect(screen.getByTestId("ml-model-version").textContent).toBe("random_forest_v1"));
  });

  it("retains the final prediction after stop and never calls /ml/predict", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(4.0, { ml_prediction: { flow_state: "severe", confidence: 0.91, disclaimer: TEST_DISCLAIMER } }));
    await waitFor(() => expect(screen.getByTestId("ml-flow-state").textContent).toBe("severe"));
    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(screen.queryByTestId("session-id")).toBeNull());
    expect(screen.getByTestId("ml-flow-state").textContent).toBe("severe");
    expect(fetchCalls().some((u) => u.includes("/ml/predict"))).toBe(false);
  });

  it("uses exactly one WebSocket for all panels of one session", async () => {
    installFetch();
    await startSession();
    act(() => MockWebSocket.latest().emitOpen());
    expect(MockWebSocket.instances).toHaveLength(1);
  });

  describe("More detail section", () => {
    const setWidth = (width: number) =>
      Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: width });
    afterEach(() => {
      window.sessionStorage.clear();
      setWidth(1024);
    });

    it("is open by default at 1920 width and closed at 1366", async () => {
      installFetch();
      setWidth(1920);
      window.sessionStorage.clear();
      await startSession();
      expect((screen.getByTestId("more-detail") as HTMLDetailsElement).open).toBe(true);
      cleanup();

      setWidth(1366);
      window.sessionStorage.clear();
      await startSession("session-2");
      expect((screen.getByTestId("more-detail") as HTMLDetailsElement).open).toBe(false);
    });

    it("remembers the choice for the session, and the session ID lives inside it", async () => {
      installFetch();
      setWidth(1366);
      window.sessionStorage.clear();
      await startSession();
      const details = screen.getByTestId("more-detail") as HTMLDetailsElement;
      expect(details.contains(screen.getByTestId("session-id"))).toBe(true);

      details.open = true;
      fireEvent(details, new Event("toggle"));
      expect(window.sessionStorage.getItem("stentguard.moreDetail")).toBe("open");
      cleanup();

      await startSession("session-2");
      expect((screen.getByTestId("more-detail") as HTMLDetailsElement).open).toBe(true);
    });
  });

  it("shows one clock, in the header, and none in the comparison panel", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(65.0));
    expect(screen.getByTestId("monitor-header-clock").textContent).toBe("01:05");
    expect(screen.queryByTestId("elapsed-clock")).toBeNull();
  });

  it("names the event timeline once, and the header is the only banner (accessibility landmarks)", async () => {
    installFetch();
    await startSession();
    openAndSend(frame(1.0));
    expect(document.querySelectorAll('section[aria-label="Event timeline"]')).toHaveLength(1);
    // A <header> outside the page's own one would be a second banner landmark; the monitor header is a labelled section.
    expect(document.querySelectorAll("header")).toHaveLength(0);
    expect(screen.getByTestId("monitor-header").tagName).toBe("SECTION");
  });

  describe("loading, error and feedback states", () => {
    it("says Connecting... while the stream connects, then Running once it opens", async () => {
      installFetch();
      await startSession();
      expect(screen.getByTestId("monitor-header-status").textContent).toContain("Connecting...");
      act(() => MockWebSocket.latest().emitOpen());
      expect(screen.getByTestId("monitor-header-status").textContent).not.toContain("Connecting");
      expectRunning();
    });

    it("confirms a start and a stop with an inline notice", async () => {
      installFetch();
      await startSession();
      expect(screen.getByTestId("action-notice").textContent).toMatch(/^Monitoring started for /);
      fireEvent.click(screen.getByRole("button", { name: "Stop" }));
      expect(screen.getByTestId("action-notice").textContent).toBe("Monitoring stopped.");
    });

    it("clears the start notice on its own after about four seconds", async () => {
      installFetch();
      await startSession();
      expect(screen.getByTestId("action-notice")).toBeTruthy();
      await waitFor(() => expect(screen.queryByTestId("action-notice")).toBeNull(), { timeout: 6000 });
    });

    it("says why Start is unavailable while monitoring runs, in visible text", async () => {
      installFetch();
      await startSession();
      act(() => MockWebSocket.latest().emitOpen());
      expect(screen.getByTestId("action-reason").textContent).toBe("Monitoring is running. Stop it before starting again.");
      expect((screen.getByRole("button", { name: "Start Monitoring" }) as HTMLButtonElement).disabled).toBe(true);
    });

    it("offers Reconnect when the stream drops unexpectedly, and Reconnect starts monitoring again", async () => {
      const log = installFetch();
      await startSession();
      act(() => MockWebSocket.latest().emitOpen());
      act(() => MockWebSocket.latest().emitClose(1006, "", false));
      await waitFor(() => expect(screen.getByTestId("reconnect")).toBeTruthy());
      const reconnect = screen.getByTestId("reconnect");
      expect(reconnect.textContent).toBe("Reconnect");
      expect(log.createBodies).toHaveLength(1);
      fireEvent.click(reconnect);
      await waitFor(() => expect(log.createBodies).toHaveLength(2));
    });

    it("shows Patient not found with a Retry that asks for the patient again", async () => {
      const log = installFetch({ patientMissing: true });
      await startSession();
      expect(screen.getByTestId("patient-not-found").textContent).toContain("Patient not found.");
      const lookups = () => vi.mocked(fetch).mock.calls.filter(([url]) => String(url).endsWith("/patients/p1")).length;
      const before = lookups();
      fireEvent.click(screen.getByTestId("patient-retry"));
      await waitFor(() => expect(lookups()).toBeGreaterThan(before));
      expect(log.createBodies.length).toBeGreaterThanOrEqual(1);
    });
  });
});

