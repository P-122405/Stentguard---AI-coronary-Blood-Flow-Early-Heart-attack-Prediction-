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
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createMockCanvasContext, MockResizeObserver } from "./testUtils/mockCanvasContext";
import App from "./App";

function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

describe("App", () => {
  beforeEach(() => {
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
          return Promise.resolve(jsonResponse({ patients: [] }));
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

  it("renders the application shell without crashing", () => {
    render(<App />);

    expect(screen.getByText("StentGuard")).toBeTruthy();
    expect(screen.getByText(/Not a medical device/)).toBeTruthy();
    expect(screen.getByText("Backend status")).toBeTruthy();
    expect(screen.getByText("Live Vessel Monitor")).toBeTruthy();
  });

  it("renders the dedicated disclaimer banner and the ML prediction panel alongside the existing panels", () => {
    render(<App />);

    expect(screen.getByTestId("disclaimer-banner")).toBeTruthy();
    expect(screen.getByTestId("vessel-canvas")).toBeTruthy();
    expect(screen.getByTestId("metrics-panel")).toBeTruthy();
    expect(screen.getByTestId("ml-prediction-panel")).toBeTruthy();
  });

  it("monitoring redesign: the patient list is the entry point, with no scenario dropdown, and a labelled healthy reference", async () => {
    render(<App />);

    expect(screen.getByTestId("patient-list")).toBeTruthy();
    expect(screen.queryByLabelText("Scenario")).toBeNull();
    expect(screen.getByTestId("reference-vessel-canvas-title").textContent).toBe("Healthy reference (simulated)");
    expect(screen.getByTestId("comparison-panel")).toBeTruthy();
    expect(await screen.findByTestId("patient-list-empty")).toBeTruthy();
  });
});
