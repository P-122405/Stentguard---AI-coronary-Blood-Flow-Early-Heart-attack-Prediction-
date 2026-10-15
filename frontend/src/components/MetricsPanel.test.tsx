/**
 * Tests for `MetricsPanel` (Phase 6 Step 6). Purely presentational --
 * tested with plain rendered SVG output, no canvas/context mocking
 * needed (unlike `VesselCanvas`), plus explicit checks that it never
 * touches `fetch`/`WebSocket` itself.
 */
import { act, cleanup, createEvent, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { SessionMetrics, StreamFrame } from "../api/types";
import { appendTracePoint, MAX_TRACE_POINTS, type SessionTrace } from "../hooks/useSessionTrace";
import { comparisonFor } from "../testUtils/comparisonFixtures";
import { dataAxis, MetricsPanel, ratioAxis, scaleToPoints, zeroBasedAxis } from "./MetricsPanel";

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
    // Colours come from design tokens via the style prop, so read the resolved stroke from there.
    const strokeOf = (el: Element) => (el as SVGElement).style.stroke || el.getAttribute("stroke");
    expect(strokeOf(patientLine)).toBe("var(--chart-patient)");
    expect(strokeOf(referenceLine)).toBe("var(--chart-reference)");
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

  it("renders the flow chart as ONE series labelled as an input -- never a patient/reference pair or a distal line", () => {
    const history = [makeFrameWithReference(0), makeFrameWithReference(1)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} />);

    const chart = screen.getByTestId("flow-chart");
    expect(chart.querySelectorAll("polyline")).toHaveLength(1);
    expect(screen.getByTestId("flow-chart-line-flow")).toBeTruthy();
    expect(screen.queryByTestId("flow-chart-line-reference")).toBeNull();
    expect(screen.queryByTestId("flow-chart-line-distal")).toBeNull();
    expect(chart.querySelectorAll(".chart-legend li")).toHaveLength(1);
    expect(screen.getByTestId("flow-chart-legend-flow").textContent).toContain(
      "Flow (same for patient and reference: flow is an input to this model)"
    );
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
    expect(chart.textContent).toContain("Velocity at the narrowest section");
    expect(screen.getByTestId("velocity-chart-y-label").textContent).toBe("Velocity (m/s)");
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

describe("MetricsPanel: difference-focused comparison charts", () => {
  afterEach(() => cleanup());

  /** Frames for one seeded patient over part of a beat, carrying the backend comparison block. */
  function patientHistory(patient: "A" | "B" | "C" | "D"): StreamFrame[] {
    const c = comparisonFor(patient);
    return [0, 0.04, 0.08, 0.12].map((t, i) => {
      const scale = 0.6 + 0.1 * i; // flow waveform phase: every drop scales with flow
      const base = makeFrameWithReference(t);
      return {
        ...base,
        pressure: { proximal: 60 + c.patient_pressure_drop_mmhg * scale, distal: 60 },
        flow: { proximal: 2.8 * scale, distal: 2.8 * scale },
        velocity: { baseline_m_s: 0.2228 * scale, stenosis_m_s: c.summary.patient_peak_stenosis_velocity_m_s * scale },
        reference: {
          ...base.reference!,
          pressure: { proximal: 60 + c.reference_pressure_drop_mmhg * scale, distal: 60 },
          flow: { proximal: 2.8 * scale, distal: 2.8 * scale },
          velocity: { baseline_m_s: 0.2228 * scale, stenosis_m_s: 0.2228 * scale },
        },
        comparison: {
          ...c,
          patient_pressure_drop_mmhg: c.patient_pressure_drop_mmhg * scale,
          reference_pressure_drop_mmhg: c.reference_pressure_drop_mmhg * scale,
        },
      };
    });
  }

  const ALL_CHARTS = [
    "pressure-drop-chart",
    "velocity-chart",
    "deviation-chart",
    "narrowing-chart",
    "pressure-chart",
    "flow-chart",
  ];

  it("orders the charts: pressure drop, velocity, deviation, narrowing, absolute pressure, flow", () => {
    render(<MetricsPanel history={patientHistory("C")} sessionMetrics={null} metricsError={null} />);
    const order = Array.from(document.querySelectorAll("figure.chart-figure")).map((f) => f.getAttribute("data-testid"));
    expect(order).toEqual(ALL_CHARTS);
  });

  it("gives every chart a y-axis label with units, a time-axis label and a legend with current readouts", () => {
    render(<MetricsPanel history={patientHistory("D")} sessionMetrics={null} metricsError={null} />);
    const yLabels: Record<string, string> = {
      "pressure-drop-chart": "Pressure drop (mmHg)",
      "velocity-chart": "Velocity (m/s)",
      "deviation-chart": "Pressure-drop ratio (x, log scale)",
      "narrowing-chart": "Residual narrowing (%)",
      "pressure-chart": "Pressure (mmHg)",
      "flow-chart": "Flow (mL/s)",
    };
    for (const id of ALL_CHARTS) {
      const yLabel = screen.getByTestId(`${id}-y-label`).textContent ?? "";
      expect(yLabel).toBe(yLabels[id]);
      expect(yLabel).toMatch(/\(.+\)$/);
      expect(screen.getByTestId(`${id}-x-label`).textContent).toBe("Simulation time (s)");
      const chart = screen.getByTestId(id);
      expect(chart.querySelectorAll(".chart-legend li").length).toBeGreaterThan(0);
      const readouts = chart.querySelectorAll(".chart-readout");
      expect(readouts.length).toBeGreaterThan(0);
      readouts.forEach((r) => expect(r.textContent).toMatch(/\d/));
    }
  });

  it.each(["pressure-drop-chart", "velocity-chart", "pressure-chart"])(
    "%s plots patient (solid) and healthy reference (dashed) with a current readout for each",
    (id) => {
      render(<MetricsPanel history={patientHistory("D")} sessionMetrics={null} metricsError={null} />);
      expect(screen.getByTestId(`${id}-line-patient`).getAttribute("stroke-dasharray")).toBeNull();
      expect(screen.getByTestId(`${id}-line-reference`).getAttribute("stroke-dasharray")).toBeTruthy();
      expect(screen.getByTestId(`${id}-readout-patient`).textContent).toMatch(/^current \d/);
      expect(screen.getByTestId(`${id}-readout-reference`).textContent).toMatch(/^current \d/);
    }
  );

  it("starts the pressure-drop and velocity axes at 0 and reads out the backend values", () => {
    render(<MetricsPanel history={patientHistory("D")} sessionMetrics={null} metricsError={null} />);
    for (const id of ["pressure-drop-chart", "velocity-chart"]) {
      expect(screen.getByTestId(id).querySelector("svg")?.getAttribute("aria-label")).toMatch(/axis 0(\.0+)? to/);
      expect(screen.queryByTestId(`${id}-axis-break`)).toBeNull();
    }
    expect(screen.getByTestId("pressure-drop-chart-readout-patient").textContent).toBe("current 2.043 mmHg");
    expect(screen.getByTestId("pressure-drop-chart-readout-reference").textContent).toBe("current 0.421 mmHg");
  });

  it("draws both labelled threshold lines, the three named status bands and the reference at 1.0 on the deviation chart", () => {
    render(<MetricsPanel history={patientHistory("B")} sessionMetrics={null} metricsError={null} />);
    const healthy = screen.getByTestId("deviation-chart-threshold-healthy");
    const deviating = screen.getByTestId("deviation-chart-threshold-deviating");
    expect(healthy.querySelector("line")).not.toBeNull();
    expect(deviating.querySelector("line")).not.toBeNull();
    expect(healthy.textContent).toContain("1.08");
    expect(deviating.textContent).toContain("3.25");
    expect(screen.getByTestId("deviation-chart-band-healthy").textContent).toBe("within healthy range");
    expect(screen.getByTestId("deviation-chart-band-deviating").textContent).toBe("deviating");
    expect(screen.getByTestId("deviation-chart-band-significant").textContent).toBe("significantly deviating");
    expect(screen.getByTestId("deviation-chart-line-reference")).toBeTruthy();
    expect(screen.getByTestId("deviation-chart").querySelectorAll("polyline")).toHaveLength(1);
    expect(screen.getByTestId("deviation-chart-readout-patient").textContent).toBe("current 1.10x");
    expect(screen.getByTestId("deviation-chart-readout-reference").textContent).toBe("1.00x");
  });

  it("puts Patient B's ratio between the two threshold lines and Patient D's above the upper one", () => {
    const yOf = (testId: string) => Number(screen.getByTestId(testId).querySelector("line")!.getAttribute("y1"));
    const patientY = () =>
      Number(screen.getByTestId("deviation-chart-line-patient").getAttribute("points")!.split(" ")[0].split(",")[1]);

    render(<MetricsPanel history={patientHistory("B")} sessionMetrics={null} metricsError={null} />);
    expect(patientY()).toBeLessThan(yOf("deviation-chart-threshold-healthy"));
    expect(patientY()).toBeGreaterThan(yOf("deviation-chart-threshold-deviating"));
    cleanup();

    render(<MetricsPanel history={patientHistory("D")} sessionMetrics={null} metricsError={null} />);
    expect(patientY()).toBeLessThan(yOf("deviation-chart-threshold-deviating"));
  });

  it("describes the deviation axis with its real bounds: 0.8 to 5 for Patient A, 0.8 to 10 for Patient D", () => {
    const aria = () => screen.getByTestId("deviation-chart").querySelector("svg")?.getAttribute("aria-label");
    render(<MetricsPanel history={patientHistory("A")} sessionMetrics={null} metricsError={null} />);
    expect(aria()).toContain("axis 0.8 to 5, log scale");
    cleanup();
    render(<MetricsPanel history={patientHistory("D")} sessionMetrics={null} metricsError={null} />);
    expect(aria()).toContain("axis 0.8 to 10, log scale");
  });

  it("captions the absolute-pressure chart with how little the pressures differ and marks its axis break", () => {
    render(<MetricsPanel history={patientHistory("D")} sessionMetrics={null} metricsError={null} />);
    const chart = screen.getByTestId("pressure-chart");
    expect(chart.textContent).toContain(
      "The absolute pressures differ by less than 2 mmHg (at most 1.80 mmHg), which is why the difference charts are shown first."
    );
    expect(screen.getByTestId("pressure-chart-axis-break")).toBeTruthy();
    expect(chart.textContent).toMatch(/The axis starts at [\d.]+ mmHg, not 0/);
  });
});

describe("chart axes", () => {
  it("ratio axis: log scale, readable for both Patient A (1.03) and Patient D (4.85)", () => {
    expect(ratioAxis(1.0266, 1.0266, 3.25)).toMatchObject({ min: 0.8, max: 5, log: true, ticks: [1, 2, 5] });
    expect(ratioAxis(4.852, 4.852, 3.25)).toMatchObject({ min: 0.8, max: 10, log: true, ticks: [1, 2, 5, 10] });
  });

  it("zero-based axis starts at 0 and covers the data", () => {
    const axis = zeroBasedAxis(2.27053);
    expect(axis.min).toBe(0);
    expect(axis.max).toBeGreaterThanOrEqual(2.27053);
    expect(axis.broken).toBe(false);
  });

  it("data axis is marked broken when it does not include 0", () => {
    const axis = dataAxis(60.28, 61.36);
    expect(axis.broken).toBe(true);
    expect(axis.min).toBeLessThanOrEqual(60.28);
    expect(axis.max).toBeGreaterThanOrEqual(61.36);
    expect(dataAxis(0, 3).broken).toBe(false);
  });
});

describe("MetricsPanel: whole-session deviation and narrowing charts", () => {
  afterEach(() => cleanup());

  function progressiveFrame(t: number, ratio: number, narrowing: number): StreamFrame {
    const c = comparisonFor("C");
    return {
      ...makeFrameWithReference(t),
      comparison: {
        ...c,
        pressure_drop_ratio: ratio,
        progression: {
          label: "Simulated progression (time-compressed, synthetic)",
          effectiveness: 1 - narrowing / 80,
          residual_stenosis_pct: narrowing,
          fraction_complete: 0.5,
          active: true,
          start_effectiveness: 0.85,
          final_effectiveness: 0.25,
          duration_s: 180,
          shape: "sigmoid",
        },
      },
    };
  }

  it("plots the whole session on the deviation chart, bounded in points, with labelled status-change markers", () => {
    let trace: SessionTrace = { points: [], spacingS: 0, statusChanges: [] };
    for (let i = 0; i <= 5000; i++) {
      trace = appendTracePoint(trace, { t: i * 0.04, ratio: 1.1 + i * 0.0006, narrowingPct: 12 + i * 0.0096 });
    }
    trace = {
      ...trace,
      statusChanges: [{ t: 143.2, from: "deviating", to: "significantly deviating", at: "2026-10-10T09:02:23Z" }],
    };
    const history = [progressiveFrame(199.96, 4.1, 60), progressiveFrame(200, 4.1, 60)];
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} trace={trace} />);

    const deviation = screen.getByTestId("deviation-chart");
    const points = (screen.getByTestId("deviation-chart-line-patient").getAttribute("points") ?? "").split(" ");
    expect(points.length).toBeLessThanOrEqual(MAX_TRACE_POINTS);
    expect(points.length).toBe(trace.points.length);
    // Starts at the session start, not at the rolling window.
    expect(deviation.textContent).toContain("0.0");
    expect(deviation.textContent).toContain("Whole session shown");
    const marker = screen.getByTestId("deviation-chart-status-marker");
    expect(marker.querySelector("line")).not.toBeNull();
    expect(marker.textContent).toBe("-> significantly deviating (143 s)");
    expect(screen.getByTestId("deviation-chart-readout-patient").textContent).toBe("current 4.10x");
  });

  it("charts narrowing over time against the reference at 0%, labelled as a simulated progression", () => {
    let trace: SessionTrace = { points: [], spacingS: 0, statusChanges: [] };
    for (let i = 0; i <= 100; i++) trace = appendTracePoint(trace, { t: i, ratio: 1.1 + i * 0.01, narrowingPct: 12 + i * 0.4 });
    render(
      <MetricsPanel
        history={[progressiveFrame(99.96, 2.1, 51.9), progressiveFrame(100, 2.1, 52)]}
        sessionMetrics={null}
        metricsError={null}
        trace={trace}
      />
    );
    const chart = screen.getByTestId("narrowing-chart");
    expect(chart.querySelector("figcaption")?.textContent).toBe("Narrowing over time");
    expect(screen.getByTestId("narrowing-chart-y-label").textContent).toBe("Residual narrowing (%)");
    expect(screen.getByTestId("narrowing-chart-readout-patient").textContent).toBe("current 52.0 %");
    expect(screen.getByTestId("narrowing-chart-readout-reference").textContent).toBe("0.0 % (no narrowing)");
    expect(chart.textContent).toContain("Simulated progression (time-compressed, synthetic)");
    const ys = (screen.getByTestId("narrowing-chart-line-patient").getAttribute("points") ?? "")
      .split(" ")
      .map((p) => Number(p.split(",")[1]));
    expect(ys[0]).toBeGreaterThan(ys[ys.length - 1]); // rising narrowing climbs the chart
  });

  it("says the narrowing is constant when the stent has no progression", () => {
    render(<MetricsPanel history={[makeFrameWithReference(0), makeFrameWithReference(1)].map((f) => ({ ...f, comparison: comparisonFor("A") }))} sessionMetrics={null} metricsError={null} />);
    expect(screen.getByTestId("narrowing-chart").textContent).toContain("No simulated progression recorded");
  });
});

describe("chart tooltip, keyboard stepping and chart filter", () => {
  afterEach(cleanup);

  const history = [0, 1, 2].map((t) => ({
    ...makeFrameWithReference(t),
    comparison: comparisonFor("A"),
    velocity: { baseline_m_s: 0.2, stenosis_m_s: 0.2 + t * 0.01 },
  }));

  it("steps through points with the arrow keys once the chart is focused, and shows time and both values", () => {
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} charts={["pressure-drop"]} />);
    const svg = screen.getByTestId("pressure-drop-chart-svg");
    expect(screen.queryByTestId("pressure-drop-chart-cursor")).toBeNull();

    act(() => svg.focus());
    expect(screen.getByTestId("pressure-drop-chart-cursor").textContent).toContain("t = 2.00 s");

    fireEvent.keyDown(svg, { key: "ArrowLeft" });
    expect(screen.getByTestId("pressure-drop-chart-cursor").textContent).toContain("t = 1.00 s");
    fireEvent.keyDown(svg, { key: "Home" });
    expect(screen.getByTestId("pressure-drop-chart-cursor").textContent).toContain("t = 0.00 s");
    fireEvent.keyDown(svg, { key: "ArrowRight" });
    expect(screen.getByTestId("pressure-drop-chart-cursor").textContent).toContain("t = 1.00 s");
    fireEvent.keyDown(svg, { key: "End" });
    expect(screen.getByTestId("pressure-drop-chart-cursor").textContent).toContain("t = 2.00 s");

    const tooltip = screen.getByTestId("pressure-drop-chart-cursor").textContent ?? "";
    expect(tooltip).toMatch(/Patient: [\d.]+ mmHg/);
    expect(tooltip).toMatch(/Healthy reference \(simulated\): [\d.]+ mmHg/);
  });

  it("follows the pointer across the chart, with the handlers on the svg and no overlay rect", () => {
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} charts={["pressure-drop"]} />);
    const svg = screen.getByTestId("pressure-drop-chart-svg");
    // No transparent overlay: it covered the chart labels and made axe report them as overlapped.
    expect(screen.queryByTestId("pressure-drop-chart-hit-area")).toBeNull();
    const width = Number(svg.getAttribute("viewBox")?.split(" ")[2]);
    vi.spyOn(svg, "getBoundingClientRect").mockReturnValue({
      left: 0, top: 0, right: width, bottom: 100, width, height: 100, x: 0, y: 0, toJSON: () => ({}),
    } as DOMRect);
    // jsdom has no PointerEvent, so clientX is set on the event by hand.
    const moveTo = (clientX: number) => {
      const event = createEvent.pointerMove(svg);
      Object.defineProperty(event, "clientX", { value: clientX });
      fireEvent(svg, event);
    };
    moveTo(0);
    expect(screen.getByTestId("pressure-drop-chart-cursor").textContent).toContain("t = 0.00 s");
    moveTo(width);
    expect(screen.getByTestId("pressure-drop-chart-cursor").textContent).toContain("t = 2.00 s");
    fireEvent.pointerLeave(svg);
    expect(screen.queryByTestId("pressure-drop-chart-cursor")).toBeNull();
  });

  it("clears the cursor when focus leaves the chart or Escape is pressed", () => {
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} charts={["velocity"]} />);
    const svg = screen.getByTestId("velocity-chart-svg");
    act(() => svg.focus());
    expect(screen.getByTestId("velocity-chart-cursor")).toBeTruthy();
    fireEvent.keyDown(svg, { key: "Escape" });
    expect(screen.queryByTestId("velocity-chart-cursor")).toBeNull();
    act(() => svg.focus());
    act(() => svg.blur());
    expect(screen.queryByTestId("velocity-chart-cursor")).toBeNull();
  });

  it("renders only the charts it is given, so each one can sit in its own row", () => {
    render(<MetricsPanel history={history} sessionMetrics={null} metricsError={null} charts={["flow"]} heading="Flow only" />);
    // A filtered chart row carries no heading of its own: the figure caption names the chart.
    expect(screen.queryByRole("heading", { name: "Flow only" })).toBeNull();
    expect(screen.queryByTestId("pressure-drop-chart")).toBeNull();
    expect(screen.queryByTestId("velocity-chart")).toBeNull();
    expect(screen.queryByTestId("metrics-empty")).toBeNull();
  });

  it("renders nothing for a filtered chart with no data, so the dashboard shows one empty state", () => {
    const { container } = render(
      <MetricsPanel history={[]} sessionMetrics={null} metricsError={null} charts={["deviation"]} />
    );
    expect(container.textContent).toBe("");
  });
});

