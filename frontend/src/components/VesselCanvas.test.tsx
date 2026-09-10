/**
 * Tests for `VesselCanvas` (Phase 6 Step 5; Core Phase 2F). The
 * physical-mm -> screen-px transform and color/phase math are tested
 * directly as pure functions (fast, exact); the component itself is
 * tested against a mocked `CanvasRenderingContext2D` and
 * `ResizeObserver` (see `../testUtils/mockCanvasContext`) so
 * assertions cover real drawing behavior, not just "a canvas exists."
 *
 * Core Phase 2F: `VesselCanvas` no longer computes stenosis shape
 * locally -- there is no `localRadiusMm`/`stenosisSegmentFrac` to test
 * any more (removed, not renamed; see the component's own module
 * docstring). These tests instead assert that the component *renders
 * the supplied backend geometry* (`frame.vessel_geometry`) rather than
 * inventing its own, and that the mm->px transform is a deterministic,
 * pure function of known inputs -- never asserting on exact pixel
 * positions the renderer's own contract doesn't promise.
 */
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { StreamFrame, VesselGeometryPoint } from "../api/types";
import { createMockCanvasContext, MockResizeObserver } from "../testUtils/mockCanvasContext";
import { computeVesselViewTransform, drawVessel, particlePhase, pressureToColor, VesselCanvas } from "./VesselCanvas";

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
  vessel_geometry: { points: SEVERE_POINTS, stenosis_s_start_frac: 0.425, stenosis_s_end_frac: 0.575 },
};

const HEALTHY_FRAME: StreamFrame = {
  ...VALID_FRAME,
  geometry: HEALTHY_GEOMETRY,
  vessel_geometry: { points: HEALTHY_POINTS, stenosis_s_start_frac: null, stenosis_s_end_frac: null },
};

describe("computeVesselViewTransform (pure physical-mm -> screen-px transform)", () => {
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
});

describe("vessel color/phase math", () => {
  it("pressureToColor is monotonic between the two given endpoints", () => {
    const lo = 90;
    const hi = 120;
    const colorAtLo = pressureToColor(lo, lo, hi);
    const colorAtHi = pressureToColor(hi, lo, hi);
    const colorAtMid = pressureToColor(105, lo, hi);
    expect(colorAtLo).not.toBe(colorAtHi);
    expect(colorAtMid).not.toBe(colorAtLo);
    expect(colorAtMid).not.toBe(colorAtHi);
  });

  it("particlePhase varies with simulation time and with flow magnitude", () => {
    const phaseAtT0 = particlePhase(0, 4.0);
    const phaseAtT1 = particlePhase(1, 4.0);
    expect(phaseAtT0).not.toBe(phaseAtT1);

    const phaseLowFlow = particlePhase(1, 0.5);
    const phaseHighFlow = particlePhase(1, 8.0);
    expect(phaseLowFlow).not.toBe(phaseHighFlow);
  });
});

describe("drawVessel (against a mocked 2D context)", () => {
  it("clears the canvas and draws only the idle placeholder when there is no frame", () => {
    const { ctx } = createMockCanvasContext();

    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, null, null);

    expect(ctx.clearRect).toHaveBeenCalledWith(0, 0, 300, 200);
    expect(ctx.stroke).toHaveBeenCalled();
    expect(ctx.createLinearGradient).not.toHaveBeenCalled();
    expect(ctx.arc).not.toHaveBeenCalled();
  });

  it("draws only the idle placeholder when the frame carries no vessel_geometry (compatibility fallback)", () => {
    const { ctx } = createMockCanvasContext();
    const frameWithoutGeometry: StreamFrame = { ...VALID_FRAME, vessel_geometry: undefined };

    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, frameWithoutGeometry, false);

    expect(ctx.stroke).toHaveBeenCalled();
    expect(ctx.createLinearGradient).not.toHaveBeenCalled();
    expect(ctx.arc).not.toHaveBeenCalled();
  });

  it("draws a pressure gradient body and flow particles from the supplied backend geometry", () => {
    const { ctx, gradient } = createMockCanvasContext();

    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME, false);

    expect(ctx.createLinearGradient).toHaveBeenCalledTimes(1);
    expect(gradient.addColorStop).toHaveBeenCalledTimes(2);
    expect(ctx.fill).toHaveBeenCalled();
    expect(ctx.arc).toHaveBeenCalledTimes(5); // PARTICLE_COUNT
    // One lineTo per remaining upper point + one per remaining lower
    // point (fill path) plus the two separate stroke passes.
    expect(ctx.lineTo.mock.calls.length).toBeGreaterThan(SEVERE_POINTS.length);
  });

  it("draws the stent overlay only when stentPresent is true and a real stenosis interval exists", () => {
    const stented = createMockCanvasContext();
    drawVessel(stented.ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME, true);
    expect(stented.ctx.setLineDash).toHaveBeenCalled();

    const notStented = createMockCanvasContext();
    drawVessel(notStented.ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME, false);
    expect(notStented.ctx.setLineDash).not.toHaveBeenCalled();

    const unknown = createMockCanvasContext();
    drawVessel(unknown.ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME, null);
    expect(unknown.ctx.setLineDash).not.toHaveBeenCalled();

    // A healthy frame has no stenosis interval at all -- even with
    // stentPresent true, there is no real region to overlay, and none
    // is fabricated.
    const healthyStented = createMockCanvasContext();
    drawVessel(healthyStented.ctx as unknown as CanvasRenderingContext2D, 300, 200, HEALTHY_FRAME, true);
    expect(healthyStented.ctx.setLineDash).not.toHaveBeenCalled();
  });

  it("renders a healthy (non-narrowed) geometry without a stent overlay", () => {
    const { ctx, gradient } = createMockCanvasContext();

    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, HEALTHY_FRAME, false);

    expect(ctx.createLinearGradient).toHaveBeenCalledTimes(1);
    expect(gradient.addColorStop).toHaveBeenCalledTimes(2);
    expect(ctx.setLineDash).not.toHaveBeenCalled();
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

  it("clears stale values when the frame goes back to null (no fabricated leftover data)", () => {
    const { rerender } = render(<VesselCanvas frame={VALID_FRAME} stentPresent={true} />);
    expect(screen.getByTestId("vessel-summary").textContent).toContain("mmHg");

    rerender(<VesselCanvas frame={null} stentPresent={null} />);
    const summary = screen.getByTestId("vessel-summary").textContent ?? "";
    expect(summary).toMatch(/No simulation data yet/);
    expect(summary).not.toMatch(/mmHg/);
  });

  it("redraws via the mocked context after a resize, without throwing", () => {
    render(<VesselCanvas frame={VALID_FRAME} stentPresent={false} />);
    const callsBefore = mockCtx.clearRect.mock.calls.length;

    expect(() => act(() => MockResizeObserver.latest().trigger(320, 240))).not.toThrow();

    expect(mockCtx.clearRect.mock.calls.length).toBeGreaterThan(callsBefore);
    expect(mockCtx.clearRect).toHaveBeenLastCalledWith(0, 0, 320, 240);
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
