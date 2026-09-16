/**
 * Integration tests for `SimulationPanel` (Phase 6 Steps 3-4): proves
 * the simulation state layer actually works end-to-end through the
 * component -- start a session -> connect -> receive a frame ->
 * pause/resume/stop -> natural completion -- using a mocked `fetch`
 * (for the REST calls, matching `App.test.tsx`'s own convention) and
 * `MockWebSocket` (for the stream, matching
 * `hooks/useSimulationStream.test.ts`'s own convention). No real
 * backend process is involved.
 *
 * Step 4 note: the component no longer displays the raw `ws_url` (a
 * WebSocket-mechanics detail `useSimulation()` now deliberately keeps
 * out of the UI layer), and a graceful stream end (normal close,
 * already-stopped) surfaces only via the unified `status` field, not
 * a dedicated close-message string -- only genuine errors (4404,
 * abnormal close) render an alert message. Tests below were adjusted
 * accordingly; this is the smallest change that matches the new
 * `useSimulation()` contract, not a weakening of coverage -- every
 * case the old tests checked (frame display, controls, natural
 * completion, 4404) is still covered here, just against the new,
 * more abstract surface.
 *
 * Step 5 note: `SimulationPanel` now also renders `VesselCanvas`.
 * Stent presence is read directly from the live frame's
 * `vessel_geometry.stent_present` (sprint fix -- previously a separate
 * `GET /scenarios/{id}` fetch, replaced because it could disagree with
 * the canonical simulation model's own stent state; see
 * `SimulationPanel.tsx`'s own module docstring). `VesselCanvas.test.tsx`
 * covers the canvas's own drawing behavior in detail; the tests here
 * only check that the real data reaches it. `ResizeObserver`/
 * `CanvasRenderingContext2D` are mocked the same way
 * `VesselCanvas.test.tsx` mocks them, since jsdom provides neither.
 *
 * Step 6 note: `SimulationPanel` now also renders `MetricsPanel` via
 * `useMetricsHistory()`, which fetches `GET /metrics/{session_id}`
 * once per session (mocked below). `useMetricsHistory.test.ts`/
 * `MetricsPanel.test.tsx` cover that hook's/component's own lifecycle
 * and rendering in detail; the tests here only check the real data
 * reaches it and that it doesn't disturb existing controls.
 *
 * Sprint note: `SimulationPanel` now also renders `ClinicalContextPanel`
 * (its own dedicated `ClinicalContextPanel.test.tsx` covers patient/
 * procedure/vessel creation in detail) and unifies Start with the
 * clinical-linked flow when a patient is selected. The shared
 * `beforeEach` mock answers `GET /patients` with an empty list so most
 * tests here exercise the plain, non-clinical Start path unaffected;
 * the dedicated "clinical-linked start" tests below install their own
 * scoped mock with a real patient, mirroring the existing
 * "preserves chart history..." test's own scoped-mock precedent.
 */
import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createMockCanvasContext, MockResizeObserver } from "../testUtils/mockCanvasContext";
import { MockWebSocket } from "../testUtils/mockWebSocket";
import { SimulationPanel } from "./SimulationPanel";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

// Phase 10 Step 2: mirrors the real backend's
// `backend.app.schemas.inference.NON_CLINICAL_DISCLAIMER` -- every
// `ml_prediction` fixture below must include it now that the field is
// required, non-optional, on `MLPredictionFrame`.
const TEST_DISCLAIMER =
  "Not a medical device. This is a synthetic, physics-simulator-trained " +
  "classification signal, never a diagnosis. Confidence is a model " +
  "confidence signal, never a diagnostic probability or a claim of " +
  "medical certainty.";

describe("SimulationPanel", () => {
  beforeEach(() => {
    MockWebSocket.reset();
    vi.stubGlobal("WebSocket", MockWebSocket);

    MockResizeObserver.reset();
    vi.stubGlobal("ResizeObserver", MockResizeObserver);
    const { ctx } = createMockCanvasContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);

    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url.endsWith("/scenarios")) {
          return Promise.resolve(
            jsonResponse({ scenarios: [{ id: "severe", label: "Severe stenosis", tags: [] }] })
          );
        }
        if (url.endsWith("/patients")) {
          // ClinicalContextPanel's own list-on-mount fetch -- most
          // SimulationPanel tests exercise the plain, non-clinical
          // start path and don't need any patients to exist.
          return Promise.resolve(jsonResponse({ patients: [] }));
        }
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
        if (/\/metrics\/[^/]+$/.test(url)) {
          return Promise.resolve(
            jsonResponse({
              session_id: "session-1",
              scenario_id: "severe",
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
              stenosis_percentage: 80,
              resistance_total_pa_s_m3: 987.654,
              units: { time: "s", flow: "mL/s", pressure: "mmHg", pressure_drop: "mmHg", velocity: "m/s" },
            })
          );
        }
        if (url.includes("/simulation/") && url.endsWith("/stop")) {
          return Promise.resolve(jsonResponse({ session_id: "session-1", status: "stopped" }));
        }
        if (url.includes("/simulation/start")) {
          return Promise.resolve(
            jsonResponse({
              session_id: "session-1",
              scenario_id: "severe",
              status: "running",
              ws_url: "/simulation/session-1/stream",
            })
          );
        }
        return Promise.reject(new Error(`unexpected fetch in test: ${url} ${init?.method ?? "GET"}`));
      })
    );
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  async function startSession() {
    render(<SimulationPanel />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe("session-1"));
  }

  it("connects a real WebSocket for the session once the session starts", async () => {
    await startSession();

    expect(screen.getByTestId("simulation-status").textContent).toBe("Status: connecting");
    expect(MockWebSocket.latest().url).toBe("ws://localhost:8000/simulation/session-1/stream");
  });

  it("reaches running once the socket opens", async () => {
    await startSession();

    act(() => {
      MockWebSocket.latest().emitOpen();
    });

    expect(screen.getByTestId("simulation-status").textContent).toBe("Status: running");
  });

  it("shows a received StreamFrame in the minimal stream display", async () => {
    await startSession();

    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage({
        t: 1.25,
        pressure: { proximal: 118.2, distal: 96.4 },
        flow: { proximal: 4.1, distal: 4.1 },
        geometry: { baseline_radius_mm: 1.5, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 8 },
        ml_prediction: { flow_state: "moderate", confidence: 0.82, disclaimer: TEST_DISCLAIMER },
      });
    });

    await waitFor(() => expect(screen.getByTestId("latest-frame")).toBeTruthy());
    expect(screen.getByTestId("ml-prediction").textContent).toBe("moderate (confidence 0.82)");
  });

  it("Core ML integration: a frame with ml_available=false renders 'ML unavailable', not a fake prediction", async () => {
    await startSession();

    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage({
        t: 1.25,
        pressure: { proximal: 118.2, distal: 96.4 },
        flow: { proximal: 4.1, distal: 4.1 },
        geometry: { baseline_radius_mm: 1.5, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 8 },
        ml_prediction: null,
        ml_available: false,
      });
    });

    await waitFor(() => expect(screen.getByTestId("ml-unavailable")).toBeTruthy());
    // The rest of the dashboard is unaffected by ML being unavailable.
    expect(screen.getByTestId("latest-frame")).toBeTruthy();
    expect(screen.getByTestId("vessel-summary").textContent).toContain("118.2 mmHg");

    // STATUS band: the ML chip reflects unavailability distinctly from
    // the (unaffected) simulation/connection chips.
    expect(screen.getByTestId("ml-status-chip").textContent).toBe("ML: unavailable");
    expect(screen.getByTestId("simulation-status").textContent).toBe("Status: running");
    expect(screen.getByTestId("connection-status").textContent).toBe("Connection: connected");
  });

  it("final visualization pass: the STATUS band shows simulation/connection/ML together, and ML reflects a real prediction once available", async () => {
    render(<SimulationPanel />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());
    expect(screen.queryByTestId("monitor-status-band")).toBeNull(); // idle: no band yet

    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe("session-1"));
    act(() => {
      MockWebSocket.latest().emitOpen();
    });
    await waitFor(() => expect(screen.getByTestId("monitor-status-band")).toBeTruthy());
    expect(screen.getByTestId("ml-status-chip").textContent).toBe("ML: warming up");

    act(() => {
      MockWebSocket.latest().emitMessage({
        t: 1.25,
        pressure: { proximal: 118.2, distal: 96.4 },
        flow: { proximal: 4.1, distal: 4.1 },
        geometry: { baseline_radius_mm: 1.5, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 8 },
        ml_prediction: { flow_state: "moderate", confidence: 0.82, disclaimer: TEST_DISCLAIMER },
      });
    });

    await waitFor(() => expect(screen.getByTestId("ml-status-chip").textContent).toBe("ML: moderate"));
  });

  it("final visualization pass: HEADER shows a standalone-mode message before any patient is selected", async () => {
    render(<SimulationPanel />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());

    expect(screen.getByTestId("monitor-header-no-patient").textContent).toMatch(/No patient selected/i);
    expect(screen.queryByTestId("monitor-header-patient-name")).toBeNull();
  });

  it("pause and resume buttons send the exact control payloads and toggle correctly", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
    });

    await waitFor(() =>
      expect((screen.getByRole("button", { name: "Pause" }) as HTMLButtonElement).disabled).toBe(false)
    );
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(MockWebSocket.latest().sent).toEqual([JSON.stringify({ action: "pause" })]);
    expect(screen.getByTestId("simulation-status").textContent).toBe("Status: paused");

    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    expect(MockWebSocket.latest().sent).toEqual([
      JSON.stringify({ action: "pause" }),
      JSON.stringify({ action: "resume" }),
    ]);
    expect(screen.getByTestId("simulation-status").textContent).toBe("Status: running");
  });

  it("stop calls the REST endpoint, disconnects the stream, and clears the session", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
    });
    const socket = MockWebSocket.latest();

    fireEvent.click(screen.getByRole("button", { name: "Stop" }));

    await waitFor(() => expect(screen.queryByTestId("session-id")).toBeNull());
    expect(socket.readyState).toBe(MockWebSocket.CLOSED);
    expect(screen.getByTestId("simulation-status").textContent).toBe("Status: stopped");
  });

  it("handles natural stream completion by reaching stopped and clearing the stale session, without a stop() call", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
    });

    act(() => {
      MockWebSocket.latest().emitClose(1000, "", true);
    });

    await waitFor(() => expect(screen.getByTestId("simulation-status").textContent).toBe("Status: stopped"));
    expect(screen.queryByTestId("session-id")).toBeNull();
  });

  it("maps an unknown-session close (4404) to a safe error status and message, without crashing", async () => {
    await startSession();

    act(() => {
      MockWebSocket.latest().emitClose(4404, "unknown session id: 'session-1'", false);
    });

    await waitFor(() => expect(screen.getByTestId("simulation-status").textContent).toBe("Status: error"));
    // Step 7: MLPredictionPanel also surfaces the same sanitized error
    // (its own explicit "Error" state requirement), so both it and
    // SimulationPanel's own error paragraph render a role="alert" now --
    // legitimately two occurrences of the identical message, not a bug.
    const alerts = screen.getAllByRole("alert");
    expect(alerts).toHaveLength(2);
    for (const alert of alerts) {
      expect(alert.textContent).toBe("This simulation session no longer exists.");
    }
  });

  it("allows starting a new session again after the previous one stopped", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitClose(1000, "", true);
    });
    await waitFor(() => expect(screen.queryByTestId("session-id")).toBeNull());

    fireEvent.click(screen.getByRole("button", { name: "Start" }));

    await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe("session-1"));
    expect(MockWebSocket.instances).toHaveLength(2);
  });

  it("shows the idle vessel visualization before any session has started", async () => {
    render(<SimulationPanel />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());

    expect(screen.getByTestId("vessel-summary").textContent).toMatch(/No simulation data yet/);
  });

  it("passes the real latestFrame through to VesselCanvas once a frame arrives", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage({
        t: 1.25,
        pressure: { proximal: 118.2, distal: 96.4 },
        flow: { proximal: 4.1, distal: 4.1 },
        geometry: { baseline_radius_mm: 1.5, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 8 },
        ml_prediction: null,
      });
    });

    await waitFor(() => expect(screen.getByTestId("vessel-summary").textContent).toContain("118.2 mmHg"));
    expect(screen.getByTestId("vessel-summary").textContent).toContain("0.90 mm");
  });

  it("shows the real stent status carried on the live frame's vessel_geometry", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage({
        t: 1.0,
        pressure: { proximal: 118.2, distal: 96.4 },
        flow: { proximal: 4.1, distal: 4.1 },
        geometry: { baseline_radius_mm: 2.0, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 6 },
        ml_prediction: null,
        vessel_geometry: {
          points: [],
          stenosis_s_start_frac: null,
          stenosis_s_end_frac: null,
          stent_present: false,
          stent_effectiveness: null,
        },
      });
    });

    await waitFor(() => expect(screen.getByTestId("vessel-summary").textContent).toContain("Stent: not present"));
  });

  it("shows 'Stent: present' when the canonical vessel_geometry reports it, with no separate fetch", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage({
        t: 1.0,
        pressure: { proximal: 118.2, distal: 96.4 },
        flow: { proximal: 4.1, distal: 4.1 },
        geometry: { baseline_radius_mm: 2.0, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 6 },
        ml_prediction: null,
        vessel_geometry: {
          points: [],
          stenosis_s_start_frac: 0.4,
          stenosis_s_end_frac: 0.6,
          stent_present: true,
          stent_effectiveness: 0.85,
        },
      });
    });

    await waitFor(() => expect(screen.getByTestId("vessel-summary").textContent).toContain("Stent: present"));
    // Regression guard for the sprint fix: no GET /scenarios/{id} call exists
    // in this test's fetch mock at all -- if the component still tried to
    // make one, it would reject with "unexpected fetch in test".
  });

  it("does not let the visualization or its data fetch break the existing simulation controls", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
    });

    await waitFor(() =>
      expect((screen.getByRole("button", { name: "Pause" }) as HTMLButtonElement).disabled).toBe(false)
    );
    fireEvent.click(screen.getByRole("button", { name: "Pause" }));
    expect(screen.getByTestId("simulation-status").textContent).toBe("Status: paused");

    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(screen.queryByTestId("session-id")).toBeNull());
    expect(screen.getByTestId("simulation-status").textContent).toBe("Status: stopped");
    // The visualization falls back to its idle state once the session ends.
    expect(screen.getByTestId("vessel-summary").textContent).toMatch(/No simulation data yet/);
  });

  it("shows the empty metrics state before any session has started", async () => {
    render(<SimulationPanel />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());

    expect(screen.getByTestId("metrics-empty").textContent).toMatch(/No simulation data yet/);
  });

  it("appends real received frames to the metrics charts and fetches GET /metrics/{session_id} once", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage({
        t: 1.0,
        pressure: { proximal: 118.2, distal: 96.4 },
        flow: { proximal: 4.1, distal: 4.1 },
        geometry: { baseline_radius_mm: 2.0, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 6 },
        ml_prediction: null,
      });
    });
    await waitFor(() => expect(screen.getByTestId("pressure-chart")).toBeTruthy());

    act(() => {
      MockWebSocket.latest().emitMessage({
        t: 1.04,
        pressure: { proximal: 119.0, distal: 96.4 },
        flow: { proximal: 4.2, distal: 4.2 },
        geometry: { baseline_radius_mm: 2.0, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 6 },
        ml_prediction: null,
      });
    });

    const line = screen.getByTestId("pressure-chart-line-proximal");
    expect((line.getAttribute("points") ?? "").split(" ")).toHaveLength(2);

    await waitFor(() =>
      expect(screen.getByTestId("derived-metrics").textContent).toContain("0.420 m/s") // mean_velocity_baseline
    );
    expect((fetch as ReturnType<typeof vi.fn>).mock.calls.filter(([u]) => /\/metrics\//.test(String(u)))).toHaveLength(1);
  });

  it("preserves chart history and derived metrics after stop, and clears them on a genuinely new session", async () => {
    // The shared beforeEach mock always returns session_id "session-1" for
    // simplicity (fine for tests that start only once) -- this test starts
    // twice and needs a genuinely different session id the second time
    // (exactly as the real backend's fresh-UUID-per-session behavior would
    // give it) for useMetricsHistory's "new session" detection to apply, so
    // it installs its own scoped fetch mock with an incrementing session id.
    let startCount = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url.endsWith("/scenarios")) {
          return Promise.resolve(
            jsonResponse({ scenarios: [{ id: "severe", label: "Severe stenosis", tags: [] }] })
          );
        }
        if (url.endsWith("/patients")) {
          // ClinicalContextPanel's own list-on-mount fetch -- most
          // SimulationPanel tests exercise the plain, non-clinical
          // start path and don't need any patients to exist.
          return Promise.resolve(jsonResponse({ patients: [] }));
        }
        if (/\/metrics\/[^/]+$/.test(url)) {
          return Promise.resolve(
            jsonResponse({
              session_id: url.split("/").pop(),
              scenario_id: "severe",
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
              stenosis_percentage: 80,
              resistance_total_pa_s_m3: 987.654,
              units: { time: "s", flow: "mL/s", pressure: "mmHg", pressure_drop: "mmHg", velocity: "m/s" },
            })
          );
        }
        if (url.includes("/simulation/") && url.endsWith("/stop")) {
          return Promise.resolve(jsonResponse({ session_id: url.split("/")[url.split("/").length - 2], status: "stopped" }));
        }
        if (url.includes("/simulation/start")) {
          startCount += 1;
          const sessionId = startCount === 1 ? "session-1" : "session-2";
          return Promise.resolve(
            jsonResponse({
              session_id: sessionId,
              scenario_id: "severe",
              status: "running",
              ws_url: `/simulation/${sessionId}/stream`,
            })
          );
        }
        return Promise.reject(new Error(`unexpected fetch in test: ${url}`));
      })
    );

    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage({
        t: 1.0,
        pressure: { proximal: 118.2, distal: 96.4 },
        flow: { proximal: 4.1, distal: 4.1 },
        geometry: { baseline_radius_mm: 2.0, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 6 },
        ml_prediction: null,
      });
    });
    await waitFor(() => expect(screen.getByTestId("pressure-chart")).toBeTruthy());

    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(screen.queryByTestId("session-id")).toBeNull());
    // Stopped: chart history and derived metrics are retained, not cleared.
    expect(screen.getByTestId("pressure-chart")).toBeTruthy();
    expect(screen.getByTestId("derived-metrics").textContent).toContain("m/s");

    fireEvent.click(screen.getByRole("button", { name: "Start" }));
    await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe("session-2"));
    // A genuinely new session clears the previous one's charts until a new frame arrives.
    expect(screen.getByTestId("metrics-empty")).toBeTruthy();
  });

  it("shows the ML prediction panel idle state before any session has started", async () => {
    render(<SimulationPanel />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());

    expect(screen.getByTestId("ml-idle")).toBeTruthy();
  });

  it("shows warmup, then the real ml_prediction from the stream, then the real model version", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
    });
    expect(screen.getByTestId("ml-warmup")).toBeTruthy();

    act(() => {
      MockWebSocket.latest().emitMessage({
        t: 1.0,
        pressure: { proximal: 118.2, distal: 96.4 },
        flow: { proximal: 4.1, distal: 4.1 },
        geometry: { baseline_radius_mm: 2.0, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 6 },
        ml_prediction: { flow_state: "moderate", confidence: 0.82, disclaimer: TEST_DISCLAIMER },
      });
    });

    await waitFor(() => expect(screen.getByTestId("ml-flow-state").textContent).toBe("moderate"));
    expect(screen.getByTestId("ml-confidence").textContent).toBe("82.0%");
    await waitFor(() => expect(screen.getByTestId("ml-model-version").textContent).toBe("random_forest_v1"));
  });

  it("retains the final prediction after stop, and does not issue a new one", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage({
        t: 1.0,
        pressure: { proximal: 118.2, distal: 96.4 },
        flow: { proximal: 4.1, distal: 4.1 },
        geometry: { baseline_radius_mm: 2.0, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 6 },
        ml_prediction: { flow_state: "severe", confidence: 0.91, disclaimer: TEST_DISCLAIMER },
      });
    });
    await waitFor(() => expect(screen.getByTestId("ml-flow-state").textContent).toBe("severe"));
    const wsCallsBefore = (fetch as ReturnType<typeof vi.fn>).mock.calls.length;

    fireEvent.click(screen.getByRole("button", { name: "Stop" }));
    await waitFor(() => expect(screen.queryByTestId("session-id")).toBeNull());

    expect(screen.getByTestId("ml-flow-state").textContent).toBe("severe");
    // Stopping must not trigger a new prediction request -- there is no
    // /ml/predict call at all, so no extra fetch beyond the stop call itself.
    expect((fetch as ReturnType<typeof vi.fn>).mock.calls.length).toBe(wsCallsBefore + 1);
    expect((fetch as ReturnType<typeof vi.fn>).mock.calls.some(([u]) => String(u).includes("/ml/predict"))).toBe(
      false
    );
  });

  it("does not introduce a duplicate WebSocket when the ML/metrics/vessel panels all consume the same session", async () => {
    await startSession();
    act(() => {
      MockWebSocket.latest().emitOpen();
    });

    expect(MockWebSocket.instances).toHaveLength(1);
  });

  describe("clinical-linked start (sprint work)", () => {
    function stubClinicalFetch() {
      vi.stubGlobal(
        "fetch",
        vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
          const url = typeof input === "string" ? input : input.toString();
          const method = init?.method ?? "GET";
          if (url.endsWith("/scenarios")) {
            return Promise.resolve(jsonResponse({ scenarios: [{ id: "severe", label: "Severe stenosis", tags: [] }] }));
          }
          if (url.endsWith("/ml/models")) {
            return Promise.resolve(jsonResponse({ models: [] }));
          }
          if (url.endsWith("/patients") && method === "GET") {
            return Promise.resolve(jsonResponse({ patients: [] }));
          }
          if (url.endsWith("/patients") && method === "POST") {
            return Promise.resolve(
              jsonResponse({
                patient_id: "p1",
                label: "Demo Patient A",
                age_years: null,
                sex: null,
                notes: null,
                created_at: "t",
                updated_at: "t",
              })
            );
          }
          if (url.endsWith("/patients/p1/procedures")) {
            return Promise.resolve(jsonResponse({ procedures: [] }));
          }
          if (url.endsWith("/monitoring/sessions") && method === "POST") {
            return Promise.resolve(
              jsonResponse({
                session_id: "mon-1",
                patient_id: "p1",
                procedure_id: null,
                simulation_session_id: null,
                scenario_id: "severe",
                status: "created",
                started_at: null,
                ended_at: null,
                created_at: "t",
                updated_at: "t",
                ws_url: null,
              })
            );
          }
          if (url.endsWith("/monitoring/sessions/mon-1/start")) {
            return Promise.resolve(
              jsonResponse({
                session_id: "mon-1",
                patient_id: "p1",
                procedure_id: null,
                simulation_session_id: "sim-linked-1",
                scenario_id: "severe",
                status: "running",
                started_at: "t",
                ended_at: null,
                created_at: "t",
                updated_at: "t",
                ws_url: "/simulation/sim-linked-1/stream",
              })
            );
          }
          if (url.endsWith("/monitoring/sessions/mon-1/stop")) {
            return Promise.resolve(
              jsonResponse({
                session_id: "mon-1",
                patient_id: "p1",
                procedure_id: null,
                simulation_session_id: "sim-linked-1",
                scenario_id: "severe",
                status: "stopped",
                started_at: "t",
                ended_at: "t",
                created_at: "t",
                updated_at: "t",
                ws_url: "/simulation/sim-linked-1/stream",
              })
            );
          }
          if (url.endsWith("/simulation/sim-linked-1/stop")) {
            return Promise.resolve(jsonResponse({ session_id: "sim-linked-1", status: "stopped" }));
          }
          return Promise.reject(new Error(`unexpected fetch in test: ${method} ${url}`));
        })
      );
    }

    it("starting with a selected patient creates and starts a real MonitoringSession, and connects to its ws_url", async () => {
      stubClinicalFetch();
      render(<SimulationPanel />);
      await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());

      fireEvent.change(screen.getByLabelText("New patient label"), { target: { value: "Demo Patient A" } });
      fireEvent.click(screen.getByRole("button", { name: "Create patient" }));
      await waitFor(() => expect(screen.getByTestId("patient-label").textContent).toBe("Demo Patient A"));

      expect(screen.getByRole("button", { name: "Start Monitoring" })).toBeTruthy();
      fireEvent.click(screen.getByRole("button", { name: "Start Monitoring" }));

      await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe("sim-linked-1"));
      expect(MockWebSocket.latest().url).toBe("ws://localhost:8000/simulation/sim-linked-1/stream");
      await waitFor(() => expect(screen.getByTestId("monitoring-session-id").textContent).toBe("mon-1"));
      expect(screen.getByTestId("monitoring-status").textContent).toBe("Status: running");

      // HEADER: the current patient is now visually obvious at the top
      // of the page, and the monitoring status is echoed there too.
      expect(screen.getByTestId("monitor-header-patient-name").textContent).toBe("Demo Patient A");
      await waitFor(() =>
        expect(screen.getByTestId("monitor-header-monitoring-status").textContent).toBe("Monitoring: running")
      );
    });

    it("stopping a clinically-linked session also stops the MonitoringSession", async () => {
      stubClinicalFetch();
      render(<SimulationPanel />);
      await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());
      fireEvent.change(screen.getByLabelText("New patient label"), { target: { value: "Demo Patient A" } });
      fireEvent.click(screen.getByRole("button", { name: "Create patient" }));
      await waitFor(() => expect(screen.getByTestId("patient-label").textContent).toBe("Demo Patient A"));
      fireEvent.click(screen.getByRole("button", { name: "Start Monitoring" }));
      await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe("sim-linked-1"));
      act(() => {
        MockWebSocket.latest().emitOpen();
      });

      fireEvent.click(screen.getByRole("button", { name: "Stop" }));

      await waitFor(() => expect(screen.getByTestId("monitoring-status").textContent).toBe("Status: stopped"));
    });

    it("surfaces an alert and never fabricates a session if starting the MonitoringSession fails after it was created", async () => {
      vi.stubGlobal(
        "fetch",
        vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
          const url = typeof input === "string" ? input : input.toString();
          const method = init?.method ?? "GET";
          if (url.endsWith("/scenarios")) {
            return Promise.resolve(jsonResponse({ scenarios: [{ id: "severe", label: "Severe stenosis", tags: [] }] }));
          }
          if (url.endsWith("/ml/models")) return Promise.resolve(jsonResponse({ models: [] }));
          if (url.endsWith("/patients") && method === "GET") return Promise.resolve(jsonResponse({ patients: [] }));
          if (url.endsWith("/patients") && method === "POST") {
            return Promise.resolve(
              jsonResponse({ patient_id: "p1", label: "Demo Patient A", age_years: null, sex: null, notes: null, created_at: "t", updated_at: "t" })
            );
          }
          if (url.endsWith("/patients/p1/procedures")) return Promise.resolve(jsonResponse({ procedures: [] }));
          if (url.endsWith("/monitoring/sessions") && method === "POST") {
            return Promise.resolve(
              jsonResponse({
                session_id: "mon-1",
                patient_id: "p1",
                procedure_id: null,
                simulation_session_id: null,
                scenario_id: "severe",
                status: "created",
                started_at: null,
                ended_at: null,
                created_at: "t",
                updated_at: "t",
                ws_url: null,
              })
            );
          }
          if (url.endsWith("/monitoring/sessions/mon-1/start")) {
            // Simulates a real failure mode: the session is not in
            // 'created' state by the time /start is called.
            return Promise.resolve(jsonResponse({ detail: "session mon-1 is 'running', not 'created'" }, 409));
          }
          return Promise.reject(new Error(`unexpected fetch in test: ${method} ${url}`));
        })
      );
      render(<SimulationPanel />);
      await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());
      fireEvent.change(screen.getByLabelText("New patient label"), { target: { value: "Demo Patient A" } });
      fireEvent.click(screen.getByRole("button", { name: "Create patient" }));
      await waitFor(() => expect(screen.getByTestId("patient-label").textContent).toBe("Demo Patient A"));

      fireEvent.click(screen.getByRole("button", { name: "Start Monitoring" }));

      await waitFor(() =>
        expect(screen.getByRole("alert").textContent).toMatch(/not 'created'/)
      );
      // No simulation session was fabricated -- the WS never connects,
      // and the Start button remains available to retry.
      expect(MockWebSocket.instances).toHaveLength(0);
      expect(screen.getByRole("button", { name: "Start Monitoring" })).toBeTruthy();
    });

    it("without a selected patient, Start still uses the original plain (non-clinical) flow", async () => {
      stubClinicalFetch();
      render(<SimulationPanel />);
      await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());

      expect(screen.getByRole("button", { name: "Start" })).toBeTruthy();
      expect(screen.queryByRole("button", { name: "Start Monitoring" })).toBeNull();
    });

    it("final demonstration polish: a created vessel's real data reaches the CLINICAL STATUS section", async () => {
      // Extends stubClinicalFetch's own endpoints with the vessel-create
      // path this test additionally exercises -- final demonstration
      // polish moved VesselSummary out of ClinicalContextPanel into
      // SimulationPanel's own CLINICAL STATUS section (positioned after
      // ML Assessment); this proves the real, already-fetched vessel
      // state still reaches it there, not a second/duplicate fetch.
      const vessel = {
        vessel_id: "v1",
        patient_id: "p1",
        procedure_id: null,
        name: "LAD segment 1",
        vessel_type: null,
        baseline_radius_mm: 2.0,
        baseline_length_mm: 40.0,
        created_at: "t",
        updated_at: "t",
      };
      vi.stubGlobal(
        "fetch",
        vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
          const url = typeof input === "string" ? input : input.toString();
          const method = init?.method ?? "GET";
          if (url.endsWith("/scenarios")) {
            return Promise.resolve(jsonResponse({ scenarios: [{ id: "severe", label: "Severe stenosis", tags: [] }] }));
          }
          if (url.endsWith("/ml/models")) return Promise.resolve(jsonResponse({ models: [] }));
          if (url.endsWith("/patients") && method === "GET") return Promise.resolve(jsonResponse({ patients: [] }));
          if (url.endsWith("/patients") && method === "POST") {
            return Promise.resolve(
              jsonResponse({ patient_id: "p1", label: "Demo Patient A", age_years: null, sex: null, notes: null, created_at: "t", updated_at: "t" })
            );
          }
          if (url.endsWith("/patients/p1/procedures")) return Promise.resolve(jsonResponse({ procedures: [] }));
          if (url.endsWith("/vessels") && method === "POST") return Promise.resolve(jsonResponse(vessel));
          if (url.endsWith("/vessels/v1/state")) {
            return Promise.resolve(jsonResponse({ vessel, lesions: [], stents: [] }));
          }
          return Promise.reject(new Error(`unexpected fetch in test: ${method} ${url}`));
        })
      );
      render(<SimulationPanel />);
      await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());

      fireEvent.change(screen.getByLabelText("New patient label"), { target: { value: "Demo Patient A" } });
      fireEvent.click(screen.getByRole("button", { name: "Create patient" }));
      await waitFor(() => expect(screen.getByLabelText("Vessel name")).toBeTruthy());

      fireEvent.click(screen.getByRole("button", { name: "Create vessel" }));

      const clinicalStatus = await screen.findByTestId("clinical-status-section");
      await waitFor(() => expect(within(clinicalStatus).getByTestId("vessel-name").textContent).toBe("LAD segment 1"));
    });

    it("Core Phase 2I: with a selected vessel, Start Monitoring sends vessel_id, never scenario_id", async () => {
      const vessel = {
        vessel_id: "v1",
        patient_id: "p1",
        procedure_id: null,
        name: "LAD segment 1",
        vessel_type: null,
        baseline_radius_mm: 2.0,
        baseline_length_mm: 40.0,
        created_at: "t",
        updated_at: "t",
      };
      let monitoringSessionCreateBody: unknown = null;
      vi.stubGlobal(
        "fetch",
        vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
          const url = typeof input === "string" ? input : input.toString();
          const method = init?.method ?? "GET";
          if (url.endsWith("/scenarios")) {
            return Promise.resolve(jsonResponse({ scenarios: [{ id: "severe", label: "Severe stenosis", tags: [] }] }));
          }
          if (url.endsWith("/ml/models")) return Promise.resolve(jsonResponse({ models: [] }));
          if (url.endsWith("/patients") && method === "GET") return Promise.resolve(jsonResponse({ patients: [] }));
          if (url.endsWith("/patients") && method === "POST") {
            return Promise.resolve(
              jsonResponse({ patient_id: "p1", label: "Demo Patient A", age_years: null, sex: null, notes: null, created_at: "t", updated_at: "t" })
            );
          }
          if (url.endsWith("/patients/p1/procedures")) return Promise.resolve(jsonResponse({ procedures: [] }));
          if (url.endsWith("/vessels") && method === "POST") return Promise.resolve(jsonResponse(vessel));
          if (url.endsWith("/vessels/v1/state")) {
            return Promise.resolve(jsonResponse({ vessel, lesions: [], stents: [] }));
          }
          if (url.endsWith("/monitoring/sessions") && method === "POST") {
            monitoringSessionCreateBody = init?.body ? JSON.parse(init.body as string) : null;
            return Promise.resolve(
              jsonResponse({
                session_id: "mon-1",
                patient_id: "p1",
                procedure_id: null,
                vessel_id: "v1",
                simulation_session_id: null,
                scenario_id: null,
                status: "created",
                started_at: null,
                ended_at: null,
                created_at: "t",
                updated_at: "t",
                ws_url: null,
              })
            );
          }
          if (url.endsWith("/monitoring/sessions/mon-1/start")) {
            return Promise.resolve(
              jsonResponse({
                session_id: "mon-1",
                patient_id: "p1",
                procedure_id: null,
                vessel_id: "v1",
                simulation_session_id: "sim-linked-1",
                scenario_id: null,
                status: "running",
                started_at: "t",
                ended_at: null,
                created_at: "t",
                updated_at: "t",
                ws_url: "/simulation/sim-linked-1/stream",
              })
            );
          }
          return Promise.reject(new Error(`unexpected fetch in test: ${method} ${url}`));
        })
      );
      render(<SimulationPanel />);
      await waitFor(() => expect(screen.getByRole("option", { name: "Severe stenosis" })).toBeTruthy());

      fireEvent.change(screen.getByLabelText("New patient label"), { target: { value: "Demo Patient A" } });
      fireEvent.click(screen.getByRole("button", { name: "Create patient" }));
      await waitFor(() => expect(screen.getByLabelText("Vessel name")).toBeTruthy());
      fireEvent.click(screen.getByRole("button", { name: "Create vessel" }));

      const clinicalStatus = await screen.findByTestId("clinical-status-section");
      await waitFor(() => expect(within(clinicalStatus).getByTestId("vessel-name").textContent).toBe("LAD segment 1"));

      fireEvent.click(screen.getByRole("button", { name: "Start Monitoring" }));
      await waitFor(() => expect(screen.getByTestId("session-id").textContent).toBe("sim-linked-1"));

      expect(monitoringSessionCreateBody).toMatchObject({ patient_id: "p1", vessel_id: "v1" });
      expect(monitoringSessionCreateBody).not.toHaveProperty("scenario_id");
    });
  });
});
