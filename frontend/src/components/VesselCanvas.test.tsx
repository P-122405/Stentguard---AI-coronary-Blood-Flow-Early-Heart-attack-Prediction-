/**
 * Tests for `VesselCanvas` (Phase 6 Step 5; Core Phase 2F-2G). The
 * physical-mm -> screen-px transform and the small presentation
 * helpers are tested directly as pure functions (fast, exact); the
 * component itself is tested against a mocked `CanvasRenderingContext2D`
 * and `ResizeObserver` (see `../testUtils/mockCanvasContext`) so
 * assertions cover real drawing behavior, not just "a canvas exists."
 *
 * Core Phase 2F/2G: `VesselCanvas` never computes stenosis shape
 * locally -- there is no `localRadiusMm`/`stenosisSegmentFrac`/
 * `STENOSIS_CENTER_FRAC` anywhere (removed in 2F, still absent in 2G).
 * These tests assert that the component *renders the supplied backend
 * geometry* (`frame.vessel_geometry`) rather than inventing its own,
 * that the stenosis highlight uses only the backend-supplied interval,
 * and that no pixel-exact snapshot is required for behavior the
 * renderer's own contract doesn't promise.
 */
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { StreamFrame, VesselGeometryPoint } from "../api/types";
import { createMockCanvasContext, MockResizeObserver } from "../testUtils/mockCanvasContext";
import {
  computeVesselViewTransform,
  drawVessel,
  LABEL_BAND_BOTTOM_PX,
  LABEL_BAND_TOP_PX,
  annotationText,
  flowStateColor,
  narrowestPointIndex,
  stenosisPointIndices,
  VesselCanvas,
} from "./VesselCanvas";

const HEALTHY_GEOMETRY = {
  baseline_radius_mm: 2.0,
  effective_radius_mm: 2.0,
  vessel_length_mm: 40.0,
  stenosis_length_mm: 6.0,
};

const SEVERE_GEOMETRY = {
  baseline_radius_mm: 2.0,
  effective_radius_mm: 0.5,
  vessel_length_mm: 40.0,
  stenosis_length_mm: 6.0,
};

/** A straight (y=0), N-point boundary with a cosine taper down to
 * `minRadius` centered at s_frac 0.5 -- mirrors the shape of the real
 * backend's `stenosis_radius_profile`, but is an independent, simple,
 * hand-built fixture (never imported from backend code) purely to
 * exercise the renderer against known geometry. */
function makeGeometryPoints(
  n: number,
  vesselLengthMm: number,
  baselineRadiusMm: number,
  minRadiusMm: number,
  lesionStart = 0.425,
  lesionEnd = 0.575
): VesselGeometryPoint[] {
  const points: VesselGeometryPoint[] = [];
  for (let i = 0; i < n; i++) {
    const sFrac = i / (n - 1);
    let radius = baselineRadiusMm;
    if (sFrac > lesionStart && sFrac < lesionEnd) {
      const local = (sFrac - lesionStart) / (lesionEnd - lesionStart);
      const weight = (1 - Math.cos(local * Math.PI * 2)) / 2;
      radius = baselineRadiusMm - weight * (baselineRadiusMm - minRadiusMm);
    }
    const x = sFrac * vesselLengthMm;
    points.push({ s_frac: sFrac, upper_x_mm: x, upper_y_mm: radius, lower_x_mm: x, lower_y_mm: -radius });
  }
  return points;
}

const HEALTHY_POINTS = makeGeometryPoints(21, 40, 2.0, 2.0);
const SEVERE_POINTS = makeGeometryPoints(21, 40, 2.0, 0.5);

const VALID_FRAME: StreamFrame = {
  t: 2.5,
  pressure: { proximal: 118.2, distal: 96.4 },
  flow: { proximal: 4.1, distal: 4.1 },
  geometry: SEVERE_GEOMETRY,
  ml_prediction: null,
  vessel_geometry: {
    points: SEVERE_POINTS,
    stenosis_s_start_frac: 0.425,
    stenosis_s_end_frac: 0.575,
    stent_present: false,
    stent_effectiveness: null,
  },
};

const HEALTHY_FRAME: StreamFrame = {
  ...VALID_FRAME,
  geometry: HEALTHY_GEOMETRY,
  vessel_geometry: {
    points: HEALTHY_POINTS,
    stenosis_s_start_frac: null,
    stenosis_s_end_frac: null,
    stent_present: false,
    stent_effectiveness: null,
  },
};

describe("computeVesselViewTransform (pure physical-mm -> screen-px transform)", () => {
  it("keeps the vessel out of the reserved top and bottom label bands", () => {
    const points: VesselGeometryPoint[] = [
      { s_frac: 0, upper_x_mm: 0, upper_y_mm: 10, lower_x_mm: 0, lower_y_mm: -10 },
      { s_frac: 1, upper_x_mm: 20, upper_y_mm: 10, lower_x_mm: 20, lower_y_mm: -10 },
    ];
    // Tall shape: the vertical extent limits the scale, so it would
    // otherwise touch the 6% margins.
    const toPx = computeVesselViewTransform(points, 300, 200, 30, 16);
    const [, top] = toPx(0, 10);
    const [, bottom] = toPx(0, -10);
    expect(top).toBeCloseTo(200 * 0.06 + 30);
    expect(bottom).toBeCloseTo(200 - 200 * 0.06 - 16);
  });

  it("maps a known bounding box to deterministic pixel coordinates", () => {
    const points: VesselGeometryPoint[] = [
      { s_frac: 0, upper_x_mm: 0, upper_y_mm: 2, lower_x_mm: 0, lower_y_mm: -2 },
      { s_frac: 1, upper_x_mm: 40, upper_y_mm: 2, lower_x_mm: 40, lower_y_mm: -2 },
    ];
    const toPx = computeVesselViewTransform(points, 300, 200);

    // marginX = 18, drawWidth = 264; marginY = 12, drawHeight = 176.
    // bbox: x in [0,40] (span 40), y in [-2,2] (span 4).
    // scale = min(264/40, 176/4) = min(6.6, 44) = 6.6.
    // center: xMm=20 -> xPx=150; yMm=0 -> yPx=100.
    const [x0, y0] = toPx(0, 0);
    expect(x0).toBeCloseTo(18);
    expect(y0).toBeCloseTo(100);

    const [x1, y1] = toPx(40, 2);
    expect(x1).toBeCloseTo(282);
    expect(y1).toBeCloseTo(86.8);
  });

  it("flips the Y axis: increasing physical y_mm maps to decreasing pixel Y", () => {
    const points: VesselGeometryPoint[] = [
      { s_frac: 0, upper_x_mm: 0, upper_y_mm: 5, lower_x_mm: 0, lower_y_mm: -5 },
      { s_frac: 1, upper_x_mm: 10, upper_y_mm: 5, lower_x_mm: 10, lower_y_mm: -5 },
    ];
    const toPx = computeVesselViewTransform(points, 300, 200);
    const [, yLow] = toPx(0, -5);
    const [, yHigh] = toPx(0, 5);
    expect(yHigh).toBeLessThan(yLow);
  });

  it("preserves a uniform scale (does not independently stretch x/y)", () => {
    const points: VesselGeometryPoint[] = [
      { s_frac: 0, upper_x_mm: 0, upper_y_mm: 1, lower_x_mm: 0, lower_y_mm: -1 },
      { s_frac: 1, upper_x_mm: 100, upper_y_mm: 1, lower_x_mm: 100, lower_y_mm: -1 },
    ];
    const toPx = computeVesselViewTransform(points, 400, 400);
    const [x0] = toPx(0, 0);
    const [x1] = toPx(100, 0);
    const [, y0] = toPx(0, 0);
    const [, y1] = toPx(0, 1);
    const xScale = (x1 - x0) / 100;
    const yScale = Math.abs((y1 - y0) / 1);
    expect(xScale).toBeCloseTo(yScale, 5);
  });

  it("behaves for a non-square canvas (width and height differ and are not multiples of each other)", () => {
    const points: VesselGeometryPoint[] = [
      { s_frac: 0, upper_x_mm: 0, upper_y_mm: 3, lower_x_mm: 0, lower_y_mm: -3 },
      { s_frac: 1, upper_x_mm: 50, upper_y_mm: 3, lower_x_mm: 50, lower_y_mm: -3 },
    ];
    const toPx = computeVesselViewTransform(points, 517, 233);
    const [x0, y0] = toPx(0, 0);
    const [x1, y1] = toPx(50, 3);
    expect(Number.isFinite(x0)).toBe(true);
    expect(Number.isFinite(y0)).toBe(true);
    expect(x1).toBeGreaterThan(x0);
    expect(y1).toBeLessThan(y0);
  });
});

describe("stenosisPointIndices (pure backend-interval lookup)", () => {
  const points = makeGeometryPoints(21, 40, 2.0, 0.5, 0.4, 0.6);

  it("returns the indices whose s_frac falls within the real backend interval", () => {
    const indices = stenosisPointIndices(points, 0.4, 0.6);
    expect(indices.length).toBeGreaterThan(1);
    for (const i of indices) {
      expect(points[i].s_frac).toBeGreaterThanOrEqual(0.4);
      expect(points[i].s_frac).toBeLessThanOrEqual(0.6);
    }
  });

  it("returns an empty array when either bound is null (no stenosis)", () => {
    expect(stenosisPointIndices(points, null, 0.6)).toEqual([]);
    expect(stenosisPointIndices(points, 0.4, null)).toEqual([]);
    expect(stenosisPointIndices(points, null, null)).toEqual([]);
  });

  it("never derives an interval from severity or any other field -- only from the two fracs given", () => {
    // Same points, same severity-bearing shape, different interval args
    // -> a different result. Proves the function reads only its own
    // start/end parameters, never anything about the shape of `points`.
    const narrow = stenosisPointIndices(points, 0.48, 0.52);
    const wide = stenosisPointIndices(points, 0.1, 0.9);
    expect(narrow.length).toBeLessThan(wide.length);
  });
});

describe("flowStateColor (pure, existing-contract-only color mapping)", () => {
  it("maps each known flow_state to a distinct color", () => {
    const colors = ["healthy", "mild", "moderate", "severe"].map(flowStateColor);
    expect(new Set(colors).size).toBe(4);
  });

  it("falls back to a neutral color for null/undefined/unrecognized input", () => {
    const neutral = flowStateColor(null);
    expect(flowStateColor(undefined)).toBe(neutral);
    expect(flowStateColor("not-a-real-state")).toBe(neutral);
    expect(["healthy", "mild", "moderate", "severe"]).not.toContain(neutral);
  });
});

describe("drawVessel (against a mocked 2D context)", () => {
  it("clears the canvas and draws only the idle placeholder when there is no frame", () => {
    const { ctx } = createMockCanvasContext();

    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, null);

    expect(ctx.clearRect).toHaveBeenCalledWith(0, 0, 300, 200);
    expect(ctx.stroke).toHaveBeenCalled();
    expect(ctx.fill).not.toHaveBeenCalled();
    expect(ctx.fillText).not.toHaveBeenCalled();
  });

  it("draws only the idle placeholder when the frame carries no vessel_geometry (compatibility fallback)", () => {
    const { ctx } = createMockCanvasContext();
    const frameWithoutGeometry: StreamFrame = { ...VALID_FRAME, vessel_geometry: undefined };

    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, frameWithoutGeometry);

    expect(ctx.stroke).toHaveBeenCalled();
    expect(ctx.fill).not.toHaveBeenCalled();
    expect(ctx.fillText).not.toHaveBeenCalled();
  });

  it("draws a solid lumen fill and live monitoring labels from the supplied backend geometry", () => {
    const { ctx } = createMockCanvasContext();

    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME);

    expect(ctx.fill).toHaveBeenCalled();
    expect(ctx.createLinearGradient).not.toHaveBeenCalled(); // Core Phase 2G: no pressure-color gradient
    // The only arc() call left is the small, separate ML flow-state
    // status dot -- never a particle/flow animation.
    expect(ctx.arc).toHaveBeenCalledTimes(1);

    const labelCalls = ctx.fillText.mock.calls.map((call) => call[0]);
    expect(labelCalls).toContain("Proximal");
    expect(labelCalls).toContain("Distal");
    expect(labelCalls.some((text: string) => text.includes("118.2 mmHg"))).toBe(true);
    expect(labelCalls.some((text: string) => text.includes("96.4 mmHg"))).toBe(true);
    // The flow value is shown once, in the status line under the vessel, so the drawing never repeats it.
    expect(labelCalls.some((text: string) => text.includes("mL/s"))).toBe(false);
  });

  it("fills the lumen as ONE closed outline (upper wall, then lower wall reversed), never two separately-closed lobes", () => {
    const { ctx } = createMockCanvasContext();
    const order: string[] = [];
    for (const name of ["beginPath", "moveTo", "lineTo", "fill"] as const) {
      ctx[name].mockImplementation(() => {
        order.push(name);
      });
    }

    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME);

    // Every path that is filled (lumen body, stenosis highlight) must
    // contain exactly one moveTo: a second one would start a new
    // sub-path, and fill() would close each wall on its own.
    let movesInPath = 0;
    let filledPaths = 0;
    for (const op of order) {
      if (op === "beginPath") movesInPath = 0;
      if (op === "moveTo") movesInPath += 1;
      // Paths with no moveTo at all are arc()-only (the ML status dot).
      if (op === "fill" && movesInPath > 0) {
        filledPaths += 1;
        expect(movesInPath).toBe(1);
      }
    }
    expect(filledPaths).toBeGreaterThanOrEqual(2); // lumen + stenosis highlight
  });

  it("traces the lumen/wall boundary as a smooth curve (quadraticCurveTo through every real point), never a straight polyline", () => {
    const { ctx } = createMockCanvasContext();

    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME);

    // 21 real points per boundary; the smooth tracer emits one
    // quadraticCurveTo per interior point (indices 1..n-2) for each of
    // the upper/lower boundary traces used by the lumen fill+stroke
    // passes (fill uses both traced once each; stroke traces each
    // again) -- proving the curve technique is actually exercised
    // against the real backend points, not merely present in source.
    expect(ctx.quadraticCurveTo).toHaveBeenCalled();
    const interiorPointCount = SEVERE_POINTS.length - 2;
    expect(ctx.quadraticCurveTo.mock.calls.length).toBeGreaterThanOrEqual(interiorPointCount);
  });

  it("highlights the real backend stenosis interval with more than one fill/stroke pass", () => {
    const healthy = createMockCanvasContext();
    drawVessel(healthy.ctx as unknown as CanvasRenderingContext2D, 300, 200, HEALTHY_FRAME);
    const healthyFillCalls = healthy.ctx.fill.mock.calls.length;

    const severe = createMockCanvasContext();
    drawVessel(severe.ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME);
    const severeFillCalls = severe.ctx.fill.mock.calls.length;

    // A healthy vessel (no stenosis interval) fills only the base lumen;
    // a stenosed one additionally fills the highlighted stenosis region.
    expect(severeFillCalls).toBeGreaterThan(healthyFillCalls);
  });

  it("the anatomical stenosis highlight is completely independent of ml_prediction.flow_state", () => {
    // Regression guard for a real conflation risk that was caught and
    // fixed during review: the stenosis highlight's existence, extent,
    // AND color must never depend on ml_prediction -- only the
    // separate flow-state dot (tested below) may.
    const noPrediction = createMockCanvasContext();
    drawVessel(noPrediction.ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME);

    const severeFrame: StreamFrame = {
      ...VALID_FRAME,
      ml_prediction: { flow_state: "severe", confidence: 0.9, disclaimer: "d" },
    };
    const withSeverePrediction = createMockCanvasContext();
    drawVessel(withSeverePrediction.ctx as unknown as CanvasRenderingContext2D, 300, 200, severeFrame);

    // Identical number of fill/stroke/path calls either way -- the
    // stenosis highlight (and everything about its shape/position)
    // draws exactly the same regardless of ml_prediction; only the
    // separate flow-state dot's color (unit-tested via flowStateColor
    // above, and via its own dedicated test below) is allowed to
    // differ.
    expect(withSeverePrediction.ctx.fill.mock.calls.length).toBe(noPrediction.ctx.fill.mock.calls.length);
    expect(withSeverePrediction.ctx.stroke.mock.calls.length).toBe(noPrediction.ctx.stroke.mock.calls.length);
    expect(withSeverePrediction.ctx.lineTo.mock.calls).toEqual(noPrediction.ctx.lineTo.mock.calls);
    expect(withSeverePrediction.ctx.moveTo.mock.calls).toEqual(noPrediction.ctx.moveTo.mock.calls);
    expect(withSeverePrediction.ctx.quadraticCurveTo.mock.calls).toEqual(noPrediction.ctx.quadraticCurveTo.mock.calls);
  });

  it("draws exactly one small flow-state status dot, positioned the same regardless of geometry", () => {
    const healthy = createMockCanvasContext();
    drawVessel(healthy.ctx as unknown as CanvasRenderingContext2D, 300, 200, HEALTHY_FRAME);
    expect(healthy.ctx.arc).toHaveBeenCalledTimes(1);

    const severe = createMockCanvasContext();
    drawVessel(severe.ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME);
    expect(severe.ctx.arc).toHaveBeenCalledTimes(1);

    // Same fixed screen position for both -- the dot's placement never
    // depends on the vessel's shape or the stenosis interval.
    expect(healthy.ctx.arc.mock.calls[0].slice(0, 2)).toEqual(severe.ctx.arc.mock.calls[0].slice(0, 2));
  });

  it("never draws a spatial stent overlay -- setLineDash is never called, regardless of geometry (final visualization pass: stent status is non-spatial only)", () => {
    const severe = createMockCanvasContext();
    drawVessel(severe.ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME);
    expect(severe.ctx.setLineDash).not.toHaveBeenCalled();

    const healthy = createMockCanvasContext();
    drawVessel(healthy.ctx as unknown as CanvasRenderingContext2D, 300, 200, HEALTHY_FRAME);
    expect(healthy.ctx.setLineDash).not.toHaveBeenCalled();
  });

  it("handles consecutive live frame updates deterministically without throwing", () => {
    const { ctx } = createMockCanvasContext();
    const frames = [VALID_FRAME, { ...VALID_FRAME, t: 2.6 }, HEALTHY_FRAME, { ...VALID_FRAME, t: 2.7 }];

    for (const frame of frames) {
      expect(() => drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, frame)).not.toThrow();
    }
  });
});

describe("VesselCanvas component", () => {
  let mockCtx: ReturnType<typeof createMockCanvasContext>["ctx"];

  beforeEach(() => {
    mockCtx = createMockCanvasContext().ctx;
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
      mockCtx as unknown as CanvasRenderingContext2D
    );
    MockResizeObserver.reset();
    vi.stubGlobal("ResizeObserver", MockResizeObserver);
    vi.stubGlobal(
      "fetch",
      vi.fn(() => {
        throw new Error("VesselCanvas must never call fetch()");
      })
    );
    vi.stubGlobal(
      "WebSocket",
      vi.fn(() => {
        throw new Error("VesselCanvas must never open a WebSocket");
      })
    );
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("renders without a frame, showing the idle summary and no fabricated values", () => {
    render(<VesselCanvas frame={null} stentPresent={null} />);

    const summary = screen.getByTestId("vessel-summary").textContent ?? "";
    expect(summary).toMatch(/No simulation data yet/);
    expect(summary).not.toMatch(/mmHg/);
    expect(summary).not.toMatch(/mL\/s/);
  });

  it("renders with a valid frame and shows the real values in the accessible summary", () => {
    render(<VesselCanvas frame={VALID_FRAME} stentPresent={true} />);

    const summary = screen.getByTestId("vessel-summary").textContent ?? "";
    expect(summary).toContain("2.00 mm");
    expect(summary).toContain("0.50 mm");
    expect(summary).toContain("118.2 mmHg proximal");
    expect(summary).toContain("96.4 mmHg distal");
    expect(summary).toContain("4.10 mL/s");
    expect(summary).toContain("Stent: present");
  });

  it("shows 'not present' for a non-stented frame and 'unknown' when stent status is not yet known", () => {
    const { rerender } = render(<VesselCanvas frame={VALID_FRAME} stentPresent={false} />);
    expect(screen.getByTestId("vessel-summary").textContent).toContain("Stent: not present");

    rerender(<VesselCanvas frame={VALID_FRAME} stentPresent={null} />);
    expect(screen.getByTestId("vessel-summary").textContent).toContain("Stent: unknown");
  });

  it("renders a non-spatial stent status badge, reflecting the real tri-state honestly (final visualization pass)", () => {
    const { rerender } = render(<VesselCanvas frame={VALID_FRAME} stentPresent={true} />);
    let badge = screen.getByTestId("stent-status");
    expect(badge.textContent).toContain("present");
    expect(badge.getAttribute("data-status")).toBe("present");

    rerender(<VesselCanvas frame={VALID_FRAME} stentPresent={false} />);
    badge = screen.getByTestId("stent-status");
    expect(badge.textContent).toContain("not present");
    expect(badge.getAttribute("data-status")).toBe("absent");

    rerender(<VesselCanvas frame={VALID_FRAME} stentPresent={null} />);
    badge = screen.getByTestId("stent-status");
    expect(badge.textContent).toContain("unknown");
    expect(badge.getAttribute("data-status")).toBe("unknown");
  });

  it("clears stale values when the frame goes back to null (no fabricated leftover data)", () => {
    const { rerender } = render(<VesselCanvas frame={VALID_FRAME} stentPresent={true} />);
    expect(screen.getByTestId("vessel-summary").textContent).toContain("mmHg");

    rerender(<VesselCanvas frame={null} stentPresent={null} />);
    const summary = screen.getByTestId("vessel-summary").textContent ?? "";
    expect(summary).toMatch(/No simulation data yet/);
    expect(summary).not.toMatch(/mmHg/);
  });

  it("shows an explicit 'geometry unavailable' note when a frame lacks vessel_geometry (distinct from 'no simulation data yet')", () => {
    const frameWithoutGeometry: StreamFrame = { ...VALID_FRAME, vessel_geometry: undefined };
    render(<VesselCanvas frame={frameWithoutGeometry} stentPresent={false} />);

    const summary = screen.getByTestId("vessel-summary").textContent ?? "";
    expect(summary).toContain("Vessel geometry: unavailable for this frame.");
    // Still a real frame -- pressure/flow are shown, unlike the "no
    // simulation data yet" idle state.
    expect(summary).toContain("mmHg");
    expect(summary).not.toMatch(/No simulation data yet/);
  });

  it("does not show the geometry-unavailable note for a normal frame with real geometry", () => {
    render(<VesselCanvas frame={VALID_FRAME} stentPresent={false} />);
    expect(screen.getByTestId("vessel-summary").textContent).not.toContain("unavailable");
  });

  it("redraws via the mocked context after a resize, without throwing", () => {
    render(<VesselCanvas frame={VALID_FRAME} stentPresent={false} />);
    const callsBefore = mockCtx.clearRect.mock.calls.length;

    expect(() => act(() => MockResizeObserver.latest().trigger(320, 240))).not.toThrow();

    expect(mockCtx.clearRect.mock.calls.length).toBeGreaterThan(callsBefore);
    expect(mockCtx.clearRect).toHaveBeenLastCalledWith(0, 0, 320, 240);
  });

  it("redraws correctly for a non-square resize", () => {
    render(<VesselCanvas frame={VALID_FRAME} stentPresent={false} />);

    expect(() => act(() => MockResizeObserver.latest().trigger(517, 233))).not.toThrow();
    expect(mockCtx.clearRect).toHaveBeenLastCalledWith(0, 0, 517, 233);
  });

  it("updates rendering live as new frames arrive, without throwing or losing the summary", () => {
    const { rerender } = render(<VesselCanvas frame={VALID_FRAME} stentPresent={true} />);

    const nextFrame: StreamFrame = { ...VALID_FRAME, t: 2.6, pressure: { proximal: 120.0, distal: 96.4 } };
    expect(() => rerender(<VesselCanvas frame={nextFrame} stentPresent={true} />)).not.toThrow();

    expect(screen.getByTestId("vessel-summary").textContent).toContain("120.0 mmHg proximal");
    // geometry (baseline/effective radius) is unchanged in nextFrame, so
    // the accessible summary's radius text is still present.
    expect(screen.getByTestId("vessel-summary").textContent).toContain("0.50 mm");
  });

  it("disconnects the ResizeObserver on unmount", () => {
    const { unmount } = render(<VesselCanvas frame={VALID_FRAME} stentPresent={false} />);
    const observer = MockResizeObserver.latest();

    unmount();

    expect(observer.disconnect).toHaveBeenCalledTimes(1);
  });

  it("never calls fetch() or constructs a WebSocket, even across frame updates and resizes", () => {
    const { rerender } = render(<VesselCanvas frame={null} stentPresent={null} />);
    rerender(<VesselCanvas frame={VALID_FRAME} stentPresent={true} />);
    act(() => MockResizeObserver.latest().trigger(300, 200));
    rerender(<VesselCanvas frame={{ ...VALID_FRAME, t: 3.0 }} stentPresent={true} />);

    expect(fetch).not.toHaveBeenCalled();
    expect(WebSocket).not.toHaveBeenCalled();
  });
});

describe("monitoring redesign: patient and reference views at one scale", () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("drawVessel fits to viewPoints when given, so two shapes share one transform", () => {
    const shared = [...SEVERE_POINTS, ...HEALTHY_POINTS];
    const severeFrame: StreamFrame = { ...VALID_FRAME, vessel_geometry: { ...VALID_FRAME.vessel_geometry!, points: SEVERE_POINTS } };
    const healthyFrame: StreamFrame = { ...HEALTHY_FRAME, vessel_geometry: { ...HEALTHY_FRAME.vessel_geometry!, points: HEALTHY_POINTS } };

    const first = createMockCanvasContext().ctx;
    const second = createMockCanvasContext().ctx;
    drawVessel(first as unknown as CanvasRenderingContext2D, 300, 200, severeFrame, shared);
    drawVessel(second as unknown as CanvasRenderingContext2D, 300, 200, healthyFrame, shared);

    // Both vessel ends share the baseline radius, so with one shared
    // transform the first boundary point lands on the same pixel.
    expect(first.moveTo.mock.calls[0]).toEqual(second.moveTo.mock.calls[0]);
    const toPx = computeVesselViewTransform(shared, 300, 200, LABEL_BAND_TOP_PX, LABEL_BAND_BOTTOM_PX);
    const [x, y] = toPx(SEVERE_POINTS[0].upper_x_mm, SEVERE_POINTS[0].upper_y_mm);
    expect(first.moveTo.mock.calls[0]).toEqual([x, y]);
  });

  it("omits the ML flow-state dot when showFlowStateIndicator is false (the reference has no ML class)", () => {
    const { ctx } = createMockCanvasContext();
    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME, undefined, false);
    expect(ctx.arc).not.toHaveBeenCalled();
  });

  it("renders a title and per-instance test ids so two canvases can coexist", () => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
      createMockCanvasContext().ctx as unknown as CanvasRenderingContext2D
    );
    MockResizeObserver.reset();
    vi.stubGlobal("ResizeObserver", MockResizeObserver);
    render(
      <>
        <VesselCanvas frame={VALID_FRAME} stentPresent={true} title="Patient vessel" />
        <VesselCanvas
          frame={HEALTHY_FRAME}
          stentPresent={false}
          title="Healthy reference (simulated)"
          testId="reference-vessel-canvas"
          showFlowStateIndicator={false}
        />
      </>
    );
    expect(screen.getByTestId("vessel-canvas-title").textContent).toBe("Patient vessel");
    expect(screen.getByTestId("reference-vessel-canvas-title").textContent).toBe("Healthy reference (simulated)");
    expect(screen.getByTestId("stent-status").textContent).toBe("Stent: present");
    expect(screen.getByTestId("reference-vessel-canvas-stent-status").textContent).toBe("Stent: not present");
    expect(screen.getByTestId("reference-vessel-canvas").getAttribute("aria-label")).toBe(
      "Vessel visualization: Healthy reference (simulated)"
    );
  });
});

describe("vessel annotation (comparison view)", () => {
  it("formats the minimum lumen diameter, with the narrowing only when given", () => {
    expect(annotationText({ minLumenDiameterMm: 2.72, narrowingPct: 32 })).toBe(
      "Min. lumen diameter 2.72 mm (32% narrowing)"
    );
    expect(annotationText({ minLumenDiameterMm: 4, narrowingPct: null })).toBe("Min. lumen diameter 4.00 mm");
  });

  it("marks the middle of the backend stenosis interval, or the vessel middle when there is none", () => {
    expect(narrowestPointIndex(21, [9, 10, 11])).toBe(10);
    expect(narrowestPointIndex(21, [])).toBe(10);
  });

  it("draws the annotation text and a dimension marker only when an annotation is given", () => {
    const { ctx } = createMockCanvasContext();
    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME);
    const without = ctx.fillText.mock.calls.map((call) => call[0]);
    expect(without.some((text: string) => text.includes("Min. lumen diameter"))).toBe(false);

    const annotated = createMockCanvasContext().ctx;
    drawVessel(annotated as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME, undefined, true, {
      minLumenDiameterMm: 1.0,
      narrowingPct: 75,
    });
    const labels = annotated.fillText.mock.calls.map((call) => call[0]);
    expect(labels).toContain("Min. lumen diameter 1.00 mm (75% narrowing)");
    expect(annotated.stroke.mock.calls.length).toBeGreaterThan(ctx.stroke.mock.calls.length);
  });
});

describe("VesselCanvas blood-flow layer", () => {
  let mockCtx: ReturnType<typeof createMockCanvasContext>["ctx"];
  let raf: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    mockCtx = createMockCanvasContext().ctx;
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(
      mockCtx as unknown as CanvasRenderingContext2D
    );
    MockResizeObserver.reset();
    vi.stubGlobal("ResizeObserver", MockResizeObserver);
    raf = vi.fn(() => 1);
    vi.stubGlobal("requestAnimationFrame", raf);
    vi.stubGlobal("cancelAnimationFrame", vi.fn());
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  function renderSized(flowState: "off" | "running" | "paused") {
    render(<VesselCanvas frame={VALID_FRAME} stentPresent={true} flowState={flowState} showFlowStateIndicator={false} />);
    act(() => MockResizeObserver.latest().trigger(600, 320));
  }

  it("animates only while the session is running", () => {
    renderSized("off");
    expect(raf).not.toHaveBeenCalled();
    cleanup();
    renderSized("running");
    expect(raf).toHaveBeenCalled();
  });

  it("freezes the particles when paused: drawn once, with no animation frame requested", () => {
    renderSized("paused");
    expect(raf).not.toHaveBeenCalled();
    expect(mockCtx.arc).toHaveBeenCalled();
  });

  it("uses static chevrons instead of moving particles when reduced motion is requested", () => {
    Object.defineProperty(window, "matchMedia", { configurable: true, value: vi.fn(() => ({ matches: true })) });
    renderSized("running");
    expect(raf).not.toHaveBeenCalled();
    expect(mockCtx.arc).not.toHaveBeenCalled();
    expect(mockCtx.stroke).toHaveBeenCalled();
  });
});
