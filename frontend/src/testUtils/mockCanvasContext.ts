/**
 * Minimal deterministic mock of `CanvasRenderingContext2D` for tests
 * (Phase 6 Step 5). jsdom does not implement a real 2D rendering
 * context -- installing the native `canvas` package to get one would
 * add a heavy new dependency for no real benefit here, so this stubs
 * just the handful of methods `VesselCanvas` actually calls, letting
 * tests assert real drawing behavior (call counts/args) instead of
 * merely asserting a `<canvas>` element exists. Core Phase 2G adds
 * `fillText`/`font`/`textAlign`/`textBaseline` for the new proximal/
 * distal and live-value text labels. Final visualization pass adds
 * `quadraticCurveTo` for the smooth (never straight-polyline) boundary
 * tracing -- see `VesselCanvas.tsx`'s own `traceSmoothPath`.
 */
import { vi } from "vitest";

export function createMockCanvasContext() {
  const gradient = { addColorStop: vi.fn() };
  const ctx = {
    fillStyle: "",
    strokeStyle: "",
    lineWidth: 1,
    lineJoin: "miter" as CanvasLineJoin,
    lineCap: "butt" as CanvasLineCap,
    globalAlpha: 1,
    setTransform: vi.fn(),
    clearRect: vi.fn(),
    fillRect: vi.fn(),
    beginPath: vi.fn(),
    closePath: vi.fn(),
    moveTo: vi.fn(),
    lineTo: vi.fn(),
    quadraticCurveTo: vi.fn(),
    arc: vi.fn(),
    stroke: vi.fn(),
    fill: vi.fn(),
    save: vi.fn(),
    restore: vi.fn(),
    clip: vi.fn(),
    setLineDash: vi.fn(),
    createLinearGradient: vi.fn(() => gradient),
    fillText: vi.fn(),
    font: "",
    textAlign: "start" as CanvasTextAlign,
    textBaseline: "alphabetic" as CanvasTextBaseline,
  };
  return { ctx, gradient };
}

/** jsdom also has no `ResizeObserver`. Instances register themselves
 * so a test can grab the most recent one and fire its callback
 * manually to simulate a container resize. */
export class MockResizeObserver {
  static instances: MockResizeObserver[] = [];

  callback: ResizeObserverCallback;
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();

  constructor(callback: ResizeObserverCallback) {
    this.callback = callback;
    MockResizeObserver.instances.push(this);
  }

  trigger(width: number, height: number): void {
    const entry = { contentRect: { width, height } } as ResizeObserverEntry;
    this.callback([entry], this as unknown as ResizeObserver);
  }

  static reset(): void {
    MockResizeObserver.instances = [];
  }

  static latest(): MockResizeObserver {
    const instance = MockResizeObserver.instances[MockResizeObserver.instances.length - 1];
    if (!instance) throw new Error("no MockResizeObserver instance has been constructed yet");
    return instance;
  }
}
