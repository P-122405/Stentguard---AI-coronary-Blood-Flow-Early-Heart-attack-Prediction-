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

/** A frame carrying the healthy reference, as a current backend sends. */
function makeFrameWithReference(t: number): StreamFrame {
  return makeFrame(t, {
    reference: {
      label: "Healthy reference (simulated)",
      pressure: { proximal: 95 + t, distal: 90 },
      flow: { proximal: 4 + t * 0.1, distal: 4 + t * 0.1 },
      velocity: { baseline_m_s: 0.2, stenosis_m_s: 0.2 },
      geometry: { baseline_radius_mm: 2, effective_radius_mm: 2, vessel_length_mm: 40, stenosis_length_mm: 6 },
      vessel_geometry: null,
    },
  });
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

  it("places points by time when times are given, so an uneven frame gap does not squeeze a beat", () => {
    // Frames at t = 0, 1, 4: by index the middle point would sit halfway;
    // by time it sits a quarter of the way across.
    const points = scaleToPoints([1, 2, 3], 100, 50, 0, 1, 3, [0, 1, 4]);
    const xs = points.split(" ").map((p) => Number(p.split(",")[0]));
    expect(xs).toEqual([0, 25, 100]);
    const byIndex = scaleToPoints([1, 2, 3], 100, 50, 0, 1, 3).split(" ").map((p) => Number(p.split(",")[0]));
    expect(byIndex).toEqual([0, 50, 100]);
  });

  it("falls back to index spacing when times are unusable (wrong length or no time span)", () => {
    const xs = (times?: number[]) =>
      scaleToPoints([1, 2, 3], 100, 50, 0, 1, 3, times).split(" ").map((p) => Number(p.split(",")[0]));
    expect(xs([0, 1])).toEqual([0, 50, 100]);
    expect(xs([2, 2, 2])).toEqual([0, 50, 100]);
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

  it("plots patient and healthy reference pressure as distinct series, distinguished by more than color alone", () => {
    const history = [makeFrameWithReference(0), makeFrameWithReference(1)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    const patientLine = screen.getByTestId("pressure-chart-line-patient");
    const referenceLine = screen.getByTestId("pressure-chart-line-reference");
    expect(patientLine.getAttribute("stroke")).not.toBe(referenceLine.getAttribute("stroke"));
    expect(referenceLine.getAttribute("stroke-dasharray")).toBeTruthy();
    expect(patientLine.getAttribute("stroke-dasharray")).toBeNull();
    expect(patientLine.getAttribute("stroke-width")).not.toBe(referenceLine.getAttribute("stroke-width"));
    // The distinction must also be readable as text, not color-only.
    expect(screen.getByTestId("pressure-chart-legend-patient").textContent).toMatch(/Patient \(solid line\)/);
    expect(screen.getByTestId("pressure-chart-legend-reference").textContent).toMatch(
      /Healthy reference \(simulated\) \(dashed line\)/
    );
  });

  it("states the fixed distal pressure in the caption instead of plotting it as a third line", () => {
    const history = [makeFrameWithReference(0), makeFrameWithReference(1)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    expect(screen.queryByTestId("pressure-chart-line-distal")).toBeNull();
    expect(screen.getByText(/fixed 90\.0 mmHg boundary condition for both patient and reference/)).toBeTruthy();
  });

  it("shows the patient line alone for frames from an older backend without a reference", () => {
    const history = [makeFrame(0), makeFrame(1)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    expect(screen.getByTestId("pressure-chart-line-patient")).toBeTruthy();
    expect(screen.queryByTestId("pressure-chart-line-reference")).toBeNull();
  });

  it("maps patient and reference pressure values onto the chart in the correct order", () => {
    const history = [makeFrameWithReference(0), makeFrameWithReference(1), makeFrameWithReference(2)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    const referenceYs = (screen.getByTestId("pressure-chart-line-reference").getAttribute("points") ?? "")
      .split(" ")
      .map((p) => Number(p.split(",")[1]));
    const patientYsForComparison = (screen.getByTestId("pressure-chart-line-patient").getAttribute("points") ?? "")
      .split(" ")
      .map((p) => Number(p.split(",")[1]));
    // Reference pressure (95..97) sits below patient pressure (100..102) on a shared scale.
    referenceYs.forEach((y, i) => expect(y).toBeGreaterThan(patientYsForComparison[i]));

    const line = screen.getByTestId("pressure-chart-line-patient");
    const points = line.getAttribute("points") ?? "";
    // 3 real points -- 100, 101, 102 mmHg, strictly increasing -- so
    // the plotted y-coordinates must strictly decrease (SVG y grows downward).
    const ys = points.split(" ").map((p) => Number(p.split(",")[1]));
    expect(ys[0]).toBeGreaterThan(ys[1]);
    expect(ys[1]).toBeGreaterThan(ys[2]);
  });

  it("shows one patient flow series (proximal == distal) plus the dashed reference, never a fabricated distal line", () => {
    const history = [makeFrameWithReference(0), makeFrameWithReference(1)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    expect(screen.getByTestId("flow-chart-line-patient")).toBeTruthy();
    expect(screen.getByTestId("flow-chart-line-reference").getAttribute("stroke-dasharray")).toBeTruthy();
    expect(screen.queryByTestId("flow-chart-line-distal")).toBeNull();
    expect(screen.getByText(/proximal = distal for this single-segment model/)).toBeTruthy();
    expect(screen.getByText(/patient and reference flow coincide/)).toBeTruthy();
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

describe("MetricsPanel: patient vs healthy reference comparison", () => {
  afterEach(() => cleanup());

  const REFERENCE_METRICS: SessionMetrics = {
    ...SESSION_METRICS,
    scenario_id: "severe--healthy-reference",
    mean_pressure: 100.25,
    mean_pressure_drop: 3.5,
    mean_velocity_stenosis: 0.42,
    stenosis_percentage: 0,
    resistance_total_pa_s_m3: 200,
    reference: null,
  };
  const WITH_REFERENCE: SessionMetrics = { ...SESSION_METRICS, reference: REFERENCE_METRICS };

  function withVelocity(frame: StreamFrame): StreamFrame {
    return {
      ...frame,
      velocity: { baseline_m_s: 0.2, stenosis_m_s: 0.9 + frame.t * 0.01 },
    };
  }

  it("shows patient, healthy reference and difference side by side for pressure and flow metrics", () => {
    const history = [makeFrameWithReference(0), makeFrameWithReference(1)];
    render(<MetricsPanel history={history} sessionMetrics={WITH_REFERENCE} metricsError={null} />);

    const table = screen.getByTestId("metrics-comparison-table");
    expect(table.textContent).toContain("Healthy reference (simulated)");
    expect(table.textContent).toContain("Difference");
    for (const group of ["Pressure", "Flow", "Velocity", "Resistance and narrowing"]) {
      expect(table.textContent).toContain(group);
    }

    expect(screen.getByTestId("metric-row-mean_pressure").textContent).toContain("112.500 mmHg");
    expect(screen.getByTestId("metric-reference-mean_pressure").textContent).toBe("100.250 mmHg");
    expect(screen.getByTestId("metric-diff-mean_pressure").textContent).toBe("+12.250 mmHg (+12.2%)");
    expect(screen.getByTestId("metric-diff-mean_pressure_drop").textContent).toBe("+14.000 mmHg (+400.0%)");
    expect(screen.getByTestId("metric-diff-mean_velocity_stenosis").textContent).toBe("+1.230 m/s (+292.9%)");
    // Reference value 0 -> no percentage.
    expect(screen.getByTestId("metric-diff-stenosis_percentage").textContent).toBe("+80.000 %");
    // Flow is the imposed input: identical, shown as "same", not highlighted.
    const flowDiff = screen.getByTestId("metric-diff-mean_flow");
    expect(flowDiff.textContent).toBe("same");
    expect(flowDiff.className).not.toContain("differs");
    expect(screen.getByTestId("metric-diff-mean_pressure").className).toContain("differs");
    expect(screen.getByTestId("metrics-comparison-note").textContent).toContain("imposed input");
  });

  it("shows the patient column alone when the backend sends no reference summary", () => {
    render(<MetricsPanel history={[makeFrame(0)]} sessionMetrics={SESSION_METRICS} metricsError={null} />);
    expect(screen.getByTestId("metrics-comparison-table").textContent).not.toContain("Difference");
    expect(screen.queryByTestId("metric-reference-mean_pressure")).toBeNull();
    expect(screen.queryByTestId("metrics-comparison-note")).toBeNull();
  });

  it("charts velocity through the narrowing for patient (solid) and reference (dashed)", () => {
    const history = [0, 1, 2].map((t) => withVelocity(makeFrameWithReference(t)));
    render(<MetricsPanel history={history} sessionMetrics={WITH_REFERENCE} metricsError={null} />);

    const chart = screen.getByTestId("velocity-chart");
    expect(chart.textContent).toContain("Velocity through the narrowing (m/s)");
    expect(chart.querySelector('[data-testid="velocity-chart-line-patient"]')).not.toBeNull();
    const reference = chart.querySelector('[data-testid="velocity-chart-line-reference"]');
    expect(reference?.getAttribute("stroke-dasharray")).toBeTruthy();
  });

  it("omits the velocity chart for frames without per-frame velocity", () => {
    render(<MetricsPanel history={[makeFrameWithReference(0)]} sessionMetrics={null} metricsError={null} />);
    expect(screen.queryByTestId("velocity-chart")).toBeNull();
  });
});

describe("MetricsPanel: large values", () => {
  afterEach(() => cleanup());

  it("shows very large resistances in scientific notation for both columns and the difference", () => {
    const patient: SessionMetrics = {
      ...SESSION_METRICS,
      resistance_total_pa_s_m3: 108111481.978,
      reference: { ...SESSION_METRICS, resistance_total_pa_s_m3: 22281692.033, reference: null },
    };
    render(<MetricsPanel history={[makeFrame(0)]} sessionMetrics={patient} metricsError={null} />);
    expect(screen.getByTestId("metric-row-resistance_total_pa_s_m3").textContent).toContain("1.081e+8 Pa·s/m³");
    expect(screen.getByTestId("metric-reference-resistance_total_pa_s_m3").textContent).toBe("2.228e+7 Pa·s/m³");
    expect(screen.getByTestId("metric-diff-resistance_total_pa_s_m3").textContent).toBe("+8.583e+7 Pa·s/m³ (+385.2%)");
  });
});
