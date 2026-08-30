/**
 * Tests for `MetricsPanel` (Phase 6 Step 6). Purely presentational --
 * tested with plain rendered SVG output, no canvas/context mocking
 * needed (unlike `VesselCanvas`), plus explicit checks that it never
 * touches `fetch`/`WebSocket` itself.
 */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { SessionMetrics, StreamFrame } from "../api/types";
import { MetricsPanel, scaleToPoints } from "./MetricsPanel";

function makeFrame(t: number, overrides: Partial<StreamFrame> = {}): StreamFrame {
  return {
    t,
    pressure: { proximal: 100 + t, distal: 90 },
    flow: { proximal: 4 + t * 0.1, distal: 4 + t * 0.1 },
    geometry: { baseline_radius_mm: 2, effective_radius_mm: 1, vessel_length_mm: 40, stenosis_length_mm: 6 },
    ml_prediction: null,
    ...overrides,
  };
}

const SESSION_METRICS: SessionMetrics = {
  session_id: "s1",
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
};

describe("scaleToPoints", () => {
  it("maps a single value to the horizontal midpoint", () => {
    const points = scaleToPoints([5], 100, 100, 10, 0, 10);
    const [x] = points.split(",").map(Number);
    expect(x).toBeCloseTo(50, 0);
  });

  it("maps the minimum and maximum to the bottom and top of the drawable area", () => {
    const points = scaleToPoints([0, 10], 100, 100, 10, 0, 10);
    const [, firstY] = points.split(" ")[0].split(",").map(Number);
    const [, lastY] = points.split(" ")[1].split(",").map(Number);
    expect(firstY).toBeGreaterThan(lastY); // min (0) is lower on screen (larger y) than max (10)
  });
});

describe("MetricsPanel", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => {
        throw new Error("MetricsPanel must never call fetch()");
      })
    );
    vi.stubGlobal(
      "WebSocket",
      vi.fn(() => {
        throw new Error("MetricsPanel must never open a WebSocket");
      })
    );
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("shows an empty state and no charts when there is no history", () => {
    render(<MetricsPanel history={[]} sessionMetrics={null} metricsError={null} />);

    expect(screen.getByTestId("metrics-empty").textContent).toMatch(/No simulation data yet/);
    expect(screen.queryByTestId("pressure-chart")).toBeNull();
    expect(screen.queryByTestId("flow-chart")).toBeNull();
  });

  it("renders pressure and flow charts from real frame history", () => {
    const history = [makeFrame(0), makeFrame(1), makeFrame(2)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    expect(screen.getByTestId("pressure-chart")).toBeTruthy();
    expect(screen.getByTestId("flow-chart")).toBeTruthy();
  });

  it("labels charts with their real units", () => {
    const history = [makeFrame(0), makeFrame(1)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    expect(screen.getByText("Pressure (mmHg)")).toBeTruthy();
    expect(screen.getByText("Flow (mL/s)")).toBeTruthy();
  });

  it("plots proximal and distal pressure as distinct series, distinguished by more than color alone", () => {
    const history = [makeFrame(0), makeFrame(1)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    const proximalLine = screen.getByTestId("pressure-chart-line-proximal");
    const distalLine = screen.getByTestId("pressure-chart-line-distal");
    expect(proximalLine.getAttribute("stroke")).not.toBe(distalLine.getAttribute("stroke"));
    expect(distalLine.getAttribute("stroke-dasharray")).toBeTruthy();
    expect(proximalLine.getAttribute("stroke-dasharray")).toBeNull();
    // The distinction must also be readable as text, not color-only.
    expect(screen.getByText(/Proximal pressure/)).toBeTruthy();
    expect(screen.getByText(/Distal pressure \(fixed reference\)/)).toBeTruthy();
  });

  it("maps proximal pressure values onto the chart in the correct order", () => {
    const history = [makeFrame(0), makeFrame(1), makeFrame(2)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    const line = screen.getByTestId("pressure-chart-line-proximal");
    const points = line.getAttribute("points") ?? "";
    // 3 real points -- 100, 101, 102 mmHg, strictly increasing -- so
    // the plotted y-coordinates must strictly decrease (SVG y grows downward).
    const ys = points.split(" ").map((p) => Number(p.split(",")[1]));
    expect(ys[0]).toBeGreaterThan(ys[1]);
    expect(ys[1]).toBeGreaterThan(ys[2]);
  });

  it("shows a single flow series (proximal == distal for this model), not two overlapping fabricated lines", () => {
    const history = [makeFrame(0), makeFrame(1)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    expect(screen.getByTestId("flow-chart-line-flow")).toBeTruthy();
    expect(screen.queryByTestId("flow-chart-line-distal")).toBeNull();
    expect(screen.getByText(/proximal = distal for this single-segment model/)).toBeTruthy();
  });

  it("shows a loading state for derived metrics before GET /metrics/{session_id} resolves", () => {
    const history = [makeFrame(0)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    expect(screen.getByText("Loading session metrics...")).toBeTruthy();
  });

  it("renders the real backend-computed derived metrics without recomputation, including velocity", () => {
    const history = [makeFrame(0)];
    render(<MetricsPanel history={history} sessionMetrics={SESSION_METRICS} metricsError={null} />);

    const derived = screen.getByTestId("derived-metrics");
    expect(derived.textContent).toContain("0.420 m/s"); // mean_velocity_baseline, verbatim
    expect(derived.textContent).toContain("1.650 m/s"); // mean_velocity_stenosis, verbatim
    expect(derived.textContent).toContain("4.200 mL/s"); // mean_flow, verbatim
    expect(derived.textContent).toContain("112.500 mmHg"); // mean_pressure, verbatim
    expect(derived.textContent).toContain("80.000 %"); // stenosis_percentage, verbatim
    expect(derived.textContent).toContain("987.654 Pa·s/m³"); // resistance, verbatim
  });

  it("shows the real sanitized metrics error instead of the loading state, without touching chart history", () => {
    const history = [makeFrame(0), makeFrame(1)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError="unknown session id: 'x'" />);

    expect(screen.getByRole("alert").textContent).toBe("unknown session id: 'x'");
    expect(screen.queryByText("Loading session metrics...")).toBeNull();
    expect(screen.getByTestId("pressure-chart")).toBeTruthy();
  });

  it("never calls fetch() or constructs a WebSocket", () => {
    render(
      <MetricsPanel history={[makeFrame(0), makeFrame(1)]} sessionMetrics={SESSION_METRICS} metricsError={null} />
    );

    expect(fetch).not.toHaveBeenCalled();
    expect(WebSocket).not.toHaveBeenCalled();
  });
});
