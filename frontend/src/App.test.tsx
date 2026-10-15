/**
 * Application-shell smoke test: renders without crashing and shows
 * the non-clinical framing text (Section 6). Network calls made by
 * `StatusOverview`/`SimulationPanel` on mount are answered by a
 * mocked `fetch` so this test has no real backend dependency.
 *
 * Phase 6 Step 5: `SimulationPanel` now renders `VesselCanvas`, which
 * uses `ResizeObserver`/`CanvasRenderingContext2D` -- neither exists
 * in jsdom, so both are stubbed the same way `VesselCanvas.test.tsx`
 * stubs them, purely so this smoke test's render doesn't throw.
 */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createMockCanvasContext, MockResizeObserver } from "./testUtils/mockCanvasContext";
import App from "./App";

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

/** A patient with no deployed stent: opening it shows the analysis view
 * without starting a stream, so these smoke tests need no WebSocket. */
const NOT_MONITORABLE = {
  patient_id: "p9",
  label: "Planned stent only",
  procedure_id: null,
  vessel_id: "v9",
  vessel_name: "RCA",
  baseline_radius_mm: 2.0,
  baseline_length_mm: 40.0,
  lesion_severity_pct: 70,
  stent_model: "DES",
  stent_effectiveness: 0.9,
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

let overviewPatients: unknown[] = [];

describe("App", () => {
  beforeEach(() => {
    overviewPatients = [];
    MockResizeObserver.reset();
    vi.stubGlobal("ResizeObserver", MockResizeObserver);
    const { ctx } = createMockCanvasContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);

    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url.includes("/health")) {
          return Promise.resolve(jsonResponse({ status: "ok", model_service_loaded: false }));
        }
        if (url.includes("/ml/models")) {
          return Promise.resolve(jsonResponse({ models: [] }));
        }
        if (url.includes("/datasets")) {
          return Promise.resolve(jsonResponse({ datasets: [] }));
        }
        if (url.includes("/monitoring/patient-overview")) {
          return Promise.resolve(jsonResponse({ patients: overviewPatients }));
        }
        if (url.includes("/scenarios")) {
          return Promise.resolve(jsonResponse({ scenarios: [] }));
        }
        if (url.includes("/patients")) {
          return Promise.resolve(jsonResponse({ patients: [] }));
        }
        return Promise.resolve(jsonResponse({}));
      })
    );
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("renders the application shell without crashing", async () => {
    render(<App />);

    expect(screen.getByText("StentGuard")).toBeTruthy();
    expect(screen.getByText(/Not a medical device/)).toBeTruthy();
    expect(screen.getByText("Backend status")).toBeTruthy();
    expect(screen.getByTestId("disclaimer-banner")).toBeTruthy();
    expect(await screen.findByTestId("patient-list-empty")).toBeTruthy();
  });

  it("has one banner and one main landmark, with the page content inside main (accessibility)", async () => {
    render(<App />);
    await screen.findByTestId("patient-list-empty");
    expect(screen.getAllByRole("banner")).toHaveLength(1);
    const main = screen.getByRole("main");
    expect(main.querySelector('[data-testid="disclaimer-banner"]')).not.toBeNull();
    expect(main.querySelector('[data-testid="patient-list-empty"]')).not.toBeNull();
  });

  it("monitoring redesign: the patient list is the entry point, with no scenario dropdown and no analysis panels yet", async () => {
    render(<App />);

    expect(screen.getByTestId("patients-view")).toBeTruthy();
    expect(screen.getByTestId("patient-list")).toBeTruthy();
    expect(screen.queryByLabelText("Scenario")).toBeNull();
    expect(screen.queryByTestId("vessel-canvas")).toBeNull();
    expect(screen.queryByTestId("metrics-panel")).toBeNull();
    expect(await screen.findByTestId("patient-list-empty")).toBeTruthy();
  });

  it("clicking a patient opens the analysis view: both vessels, comparison, ML and metrics panels", async () => {
    overviewPatients = [NOT_MONITORABLE];
    render(<App />);

    fireEvent.click(await screen.findByTestId("patient-row-p9"));

    expect(screen.getByTestId("analysis-view")).toBeTruthy();
    expect(screen.getByTestId("disclaimer-banner")).toBeTruthy();
    expect(screen.getByTestId("vessel-canvas")).toBeTruthy();
    expect(screen.getByTestId("reference-vessel-canvas-title").textContent).toBe("Healthy reference (simulated)");
    expect(screen.getByTestId("comparison-panel")).toBeTruthy();
    expect(screen.getByTestId("ml-prediction-panel")).toBeTruthy();
    expect(screen.getByTestId("metrics-panel")).toBeTruthy();
  });
});
