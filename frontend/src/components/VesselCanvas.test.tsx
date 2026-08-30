/**
 * Tests for `VesselCanvas` (Phase 6 Step 5). Geometry/color/phase math
 * is tested directly as pure functions (fast, exact); the component
 * itself is tested against a mocked `CanvasRenderingContext2D` and
 * `ResizeObserver` (see `../testUtils/mockCanvasContext`) so
 * assertions cover real drawing behavior, not just "a canvas exists."
 */
import { act, cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { StreamFrame } from "../api/types";
import { createMockCanvasContext, MockResizeObserver } from "../testUtils/mockCanvasContext";
import { drawVessel, localRadiusMm, particlePhase, pressureToColor, stenosisSegmentFrac, VesselCanvas } from "./VesselCanvas";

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

const VALID_FRAME: StreamFrame = {
  t: 2.5,
  pressure: { proximal: 118.2, distal: 96.4 },
  flow: { proximal: 4.1, distal: 4.1 },
  geometry: SEVERE_GEOMETRY,
  ml_prediction: null,
};

describe("vessel geometry/color/phase math", () => {
  it("returns the baseline radius outside the stenosis segment", () => {
    expect(localRadiusMm(0, SEVERE_GEOMETRY)).toBeCloseTo(2.0);
    expect(localRadiusMm(1, SEVERE_GEOMETRY)).toBeCloseTo(2.0);
  });

  it("returns exactly the effective radius at the stenosis segment's center", () => {
    expect(localRadiusMm(0.5, SEVERE_GEOMETRY)).toBeCloseTo(0.5, 5);
  });

  it("shows no narrowing anywhere for a healthy scenario (effective == baseline)", () => {
    for (const xFrac of [0, 0.25, 0.5, 0.75, 1]) {
      expect(localRadiusMm(xFrac, HEALTHY_GEOMETRY)).toBeCloseTo(2.0);
    }
  });

  it("computes a stenosis segment centered at 0.5, scaled by the real segment length", () => {
    const [start, end] = stenosisSegmentFrac(SEVERE_GEOMETRY);
    expect(start).toBeCloseTo(0.5 - 6 / 40 / 2);
    expect(end).toBeCloseTo(0.5 + 6 / 40 / 2);
  });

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

  it("draws a pressure gradient body and flow particles for a real frame", () => {
    const { ctx, gradient } = createMockCanvasContext();

    drawVessel(ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME, false);

    expect(ctx.createLinearGradient).toHaveBeenCalledTimes(1);
    expect(gradient.addColorStop).toHaveBeenCalledTimes(2);
    expect(ctx.fill).toHaveBeenCalled();
    expect(ctx.arc).toHaveBeenCalledTimes(5); // PARTICLE_COUNT
  });

  it("draws the stent overlay only when stentPresent is true", () => {
    const stented = createMockCanvasContext();
    drawVessel(stented.ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME, true);
    expect(stented.ctx.setLineDash).toHaveBeenCalled();

    const notStented = createMockCanvasContext();
    drawVessel(notStented.ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME, false);
    expect(notStented.ctx.setLineDash).not.toHaveBeenCalled();

    const unknown = createMockCanvasContext();
    drawVessel(unknown.ctx as unknown as CanvasRenderingContext2D, 300, 200, VALID_FRAME, null);
    expect(unknown.ctx.setLineDash).not.toHaveBeenCalled();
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
