/**
 * Phase 6 Step 5 / Core Phase 2F: Canvas 2D vessel visualization
 * (Section 28: "Canvas 2D ... the vessel is a tapered tube in
 * cross-section"). Purely presentational -- receives the real
 * `StreamFrame` (reused unmodified from `api/types.ts`) and a
 * `stentPresent` flag as props; has no knowledge of API URLs, session
 * ids, WebSocket mechanics, `useSimulation()`, or any backend
 * implementation detail. All drawn quantities come directly from
 * `frame`/`stentPresent` -- nothing here computes simulation physics
 * or a new metric; see `describeFrame` and the drawing helpers below
 * for exactly what each visual element encodes and why.
 *
 * DATA OWNERSHIP (Core Phase 2F): the vessel's SHAPE -- where the
 * stenosis is, how wide it is, how severe the narrowing is, what the
 * centerline/radius profile looks like -- is decided exclusively by
 * the canonical backend simulation geometry
 * (`simulation/stentguard_sim/vessel_state.py`/`vessel_geometry.py`/
 * `stenosis_profile.py`), reaches this component pre-computed as
 * `frame.vessel_geometry` (`VesselGeometryPayload`: an upper/lower
 * boundary point per centerline sample, plus the real lesion
 * interval), and is only ever RENDERED here -- never recomputed,
 * reinterpreted, or second-guessed. This component's only geometric
 * responsibility is the pure physical-mm -> screen-px transform
 * (`computeVesselViewTransform`, below), never a decision about the
 * vessel's actual shape. Earlier revisions of this component computed
 * a schematic stenosis shape locally (`STENOSIS_CENTER_FRAC`,
 * `localRadiusMm`, `stenosisSegmentFrac`); those are removed, not
 * renamed -- there is now exactly one source of vessel geometry truth,
 * and it is the backend's.
 *
 * COMPATIBILITY FALLBACK: `vessel_geometry` is optional/nullable on
 * `StreamFrame` purely so an older backend (or a test fixture that
 * predates Core Phase 2F) can't crash this component. When absent, the
 * SAME flat, unnarrowed idle tube already drawn before any frame ever
 * arrives is drawn instead (`drawIdlePlaceholder`) -- never a
 * regenerated local stenosis shape. This fallback is not the normal
 * path: a current, real backend always populates `vessel_geometry`.
 *
 * Stent presence: `StreamFrame` carries no per-frame stent field. It
 * is a per-scenario, not per-frame, fact -- `ScenarioConfig.stent
 * .present` (`GET /scenarios/{id}`, already implemented in Phase 5) is
 * the real, existing contract for it; `SimulationPanel` fetches that
 * and passes it down as `stentPresent`, so this component never needs
 * API access of its own. The backend's own `StentRegion` carries no
 * real stent *location* (Core Phase 2C/2E scope limit) -- so the stent
 * overlay is drawn across the real, backend-supplied stenosis interval
 * (the only real spatial region this system has), exactly the same
 * "visual cue only, not a geometric simulation" convention Section 28
 * already established, never a fabricated independent stent location.
 *
 * Render loop: there is none. A redraw happens synchronously whenever
 * `frame`/`stentPresent`/container size change -- driven entirely by
 * the already-paced WS stream (Step 3), never a second clock. Flow
 * "particles" are positioned by a deterministic function of the
 * current frame's own `t` and `flow.proximal` (`particlePhase`), never
 * interpolated between frames or advanced independently.
 */
import { useEffect, useRef, useState } from "react";

import type { StreamFrame, VesselGeometryPoint } from "../api/types";

const PARTICLE_COUNT = 5;
const PARTICLE_RADIUS_PX = 3;
const MARGIN_FRAC = 0.06;

export interface VesselCanvasProps {
  /** Most recent validated stream frame, or `null` before one has arrived / after a session ends. */
  frame: StreamFrame | null;
  /** Whether the active scenario is a post-stent configuration. `null` while unknown (e.g. still loading). */
  stentPresent: boolean | null;
}

type PixelPoint = [number, number];

/** Pure physical-mm -> screen-px "fit to view" transform (Core Phase
 * 2F): a single uniform scale (never independently stretched per
 * axis, so curvature is never visually exaggerated or flattened),
 * fit to the real geometry's own bounding box, centered in the
 * available canvas area, with the Y axis flipped (physical +y renders
 * upward) since canvas pixel Y increases downward. Exported for direct
 * mathematical testing. */
export function computeVesselViewTransform(
  points: readonly VesselGeometryPoint[],
  width: number,
  height: number
): (xMm: number, yMm: number) => PixelPoint {
  const marginX = width * MARGIN_FRAC;
  const drawWidth = Math.max(1e-6, width - marginX * 2);
  const marginY = height * MARGIN_FRAC;
  const drawHeight = Math.max(1e-6, height - marginY * 2);

  const xs: number[] = [];
  const ys: number[] = [];
  for (const p of points) {
    xs.push(p.upper_x_mm, p.lower_x_mm);
    ys.push(p.upper_y_mm, p.lower_y_mm);
  }
  const minX = xs.length > 0 ? Math.min(...xs) : 0;
  const maxX = xs.length > 0 ? Math.max(...xs) : 0;
  const minY = ys.length > 0 ? Math.min(...ys) : 0;
  const maxY = ys.length > 0 ? Math.max(...ys) : 0;

  const spanX = Math.max(maxX - minX, 1e-6);
  const spanY = Math.max(maxY - minY, 1e-6);
  const scale = Math.min(drawWidth / spanX, drawHeight / spanY);

  const centerXMm = (minX + maxX) / 2;
  const centerYMm = (minY + maxY) / 2;
  const centerXPx = marginX + drawWidth / 2;
  const centerYPx = marginY + drawHeight / 2;

  return (xMm: number, yMm: number): PixelPoint => [
    centerXPx + (xMm - centerXMm) * scale,
    centerYPx - (yMm - centerYMm) * scale,
  ];
}

/** Maps an mmHg value to a color between the two real proximal/distal
 * readings (`lo`/`hi`) -- a relative rendering scale, not a fixed
 * clinical threshold, and deliberately not a red/green pairing so
 * meaning is never carried by color alone (see the accessible summary
 * text for the actual numbers). */
export function pressureToColor(mmHg: number, lo: number, hi: number): string {
  const span = hi - lo;
  const t = span > 0 ? Math.min(1, Math.max(0, (mmHg - lo) / span)) : 0.5;
  const hue = 210 - t * 150; // cool blue (lower) -> warm amber (higher)
  return `hsl(${hue}, 65%, 50%)`;
}

/** Animation phase (0..1) for a flow particle, as a deterministic
 * function of the current frame's own simulation time and flow rate.
 * The speed scale below is an illustrative visual mapping only -- it
 * is never displayed as a value and is not a physical velocity. */
export function particlePhase(simTimeS: number, flowMlS: number): number {
  const cyclesPerSecond = 0.15 + Math.min(0.6, Math.abs(flowMlS) * 0.05);
  const phase = (simTimeS * cyclesPerSecond) % 1;
  return phase < 0 ? phase + 1 : phase;
}

function formatStentStatus(stentPresent: boolean | null): string {
  if (stentPresent === null) return "unknown";
  return stentPresent ? "present" : "not present";
}

function describeFrame(frame: StreamFrame | null, stentPresent: boolean | null): string {
  if (!frame) {
    return "No simulation data yet -- start a simulation to see the vessel visualization.";
  }
  const { geometry, pressure, flow } = frame;
  return (
    `Vessel: baseline radius ${geometry.baseline_radius_mm.toFixed(2)} mm, narrowed to ` +
    `${geometry.effective_radius_mm.toFixed(2)} mm over a ${geometry.stenosis_length_mm.toFixed(1)} mm segment ` +
    `(vessel length ${geometry.vessel_length_mm.toFixed(1)} mm). Stent: ${formatStentStatus(stentPresent)}. ` +
    `Flow: ${flow.proximal.toFixed(2)} mL/s toward the distal end. ` +
    `Pressure: ${pressure.proximal.toFixed(1)} mmHg proximal, ${pressure.distal.toFixed(1)} mmHg distal.`
  );
}

/** The flat, unnarrowed placeholder tube: drawn both before any frame
 * has arrived and, as a compatibility fallback only, when a frame
 * lacks canonical geometry (see module docstring). Never derived from
 * any scenario's real data. */
function drawIdlePlaceholder(ctx: CanvasRenderingContext2D, marginX: number, drawWidth: number, height: number): void {
  const centerY = height / 2;
  const idleHalfPx = height * 0.12;
  ctx.strokeStyle = "#9aa5b1";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(marginX, centerY - idleHalfPx);
  ctx.lineTo(marginX + drawWidth, centerY - idleHalfPx);
  ctx.moveTo(marginX, centerY + idleHalfPx);
  ctx.lineTo(marginX + drawWidth, centerY + idleHalfPx);
  ctx.stroke();
}

/** Pure(-ish) draw pass: given a 2D context already sized to
 * `width`/`height` CSS pixels, clears and redraws the whole scene.
 * Exported for direct testing against a mocked context. */
export function drawVessel(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  frame: StreamFrame | null,
  stentPresent: boolean | null
): void {
  ctx.clearRect(0, 0, width, height);
  if (width <= 0 || height <= 0) return;

  const marginX = width * MARGIN_FRAC;
  const drawWidth = Math.max(0, width - marginX * 2);

  if (!frame) {
    drawIdlePlaceholder(ctx, marginX, drawWidth, height);
    return;
  }

  const vesselGeometry = frame.vessel_geometry;
  if (!vesselGeometry || vesselGeometry.points.length < 2) {
    // Compatibility fallback only -- see module docstring. Never a
    // reintroduced local stenosis model.
    drawIdlePlaceholder(ctx, marginX, drawWidth, height);
    return;
  }

  const { pressure, flow, t } = frame;
  const points = vesselGeometry.points;
  const toPx = computeVesselViewTransform(points, width, height);
  const upperPx: PixelPoint[] = points.map((p) => toPx(p.upper_x_mm, p.upper_y_mm));
  const lowerPx: PixelPoint[] = points.map((p) => toPx(p.lower_x_mm, p.lower_y_mm));
  const centerlinePx: PixelPoint[] = points.map((_, i) => [
    (upperPx[i][0] + lowerPx[i][0]) / 2,
    (upperPx[i][1] + lowerPx[i][1]) / 2,
  ]);

  // Filled body: a pressure color gradient between the model's two
  // known real endpoint values (Section 28: "Pressure: color gradient
  // along the vessel wall") -- the model has no continuous spatial
  // pressure field to sample, so this is a rendering interpolation
  // between two real numbers, not a fabricated profile.
  const lo = Math.min(pressure.proximal, pressure.distal);
  const hi = Math.max(pressure.proximal, pressure.distal);
  const gradient = ctx.createLinearGradient(upperPx[0][0], 0, upperPx[upperPx.length - 1][0], 0);
  gradient.addColorStop(0, pressureToColor(pressure.proximal, lo, hi));
  gradient.addColorStop(1, pressureToColor(pressure.distal, lo, hi));

  ctx.beginPath();
  ctx.moveTo(upperPx[0][0], upperPx[0][1]);
  for (const [x, y] of upperPx.slice(1)) ctx.lineTo(x, y);
  for (const [x, y] of [...lowerPx].reverse()) ctx.lineTo(x, y);
  ctx.closePath();
  ctx.fillStyle = gradient;
  ctx.fill();

  ctx.strokeStyle = "#2b2f36";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(upperPx[0][0], upperPx[0][1]);
  for (const [x, y] of upperPx.slice(1)) ctx.lineTo(x, y);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(lowerPx[0][0], lowerPx[0][1]);
  for (const [x, y] of lowerPx.slice(1)) ctx.lineTo(x, y);
  ctx.stroke();

  // Stent overlay -- "visual cue only, not a geometric simulation"
  // (Section 28) -- drawn only when the real scenario config says so,
  // across the real backend-supplied stenosis interval (see module
  // docstring: the backend has no separate real stent location).
  const { stenosis_s_start_frac: start, stenosis_s_end_frac: end } = vesselGeometry;
  if (stentPresent && start !== null && end !== null) {
    const indices = points.reduce<number[]>((acc, p, i) => {
      if (p.s_frac >= start && p.s_frac <= end) acc.push(i);
      return acc;
    }, []);

    if (indices.length >= 2) {
      ctx.save();
      ctx.strokeStyle = "#6b7280";
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(...upperPx[indices[0]]);
      for (const i of indices.slice(1)) ctx.lineTo(...upperPx[i]);
      ctx.moveTo(...lowerPx[indices[0]]);
      for (const i of indices.slice(1)) ctx.lineTo(...lowerPx[i]);
      const braceCount = Math.min(4, indices.length - 1);
      for (let k = 0; k <= braceCount; k++) {
        const i = indices[Math.round((k / braceCount) * (indices.length - 1))];
        ctx.moveTo(...upperPx[i]);
        ctx.lineTo(...lowerPx[i]);
      }
      ctx.stroke();
      ctx.restore();
    }
  }

  // Flow direction/magnitude: particles moving proximal -> distal
  // (the model's only flow direction), following the real centerline
  // and positioned by the frame's own t/flow -- never a second clock,
  // never interpolated between frames.
  ctx.fillStyle = "#1f6feb";
  for (let i = 0; i < PARTICLE_COUNT; i++) {
    const phase = (particlePhase(t, flow.proximal) + i / PARTICLE_COUNT) % 1;
    const idx = Math.min(centerlinePx.length - 1, Math.round(phase * (centerlinePx.length - 1)));
    const [x, y] = centerlinePx[idx];
    ctx.beginPath();
    ctx.arc(x, y, PARTICLE_RADIUS_PX, 0, Math.PI * 2);
    ctx.fill();
  }
}

export function VesselCanvas({ frame, stentPresent }: VesselCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    setSize({ width: container.clientWidth, height: container.clientHeight });

    const observer = new ResizeObserver((entries) => {
      const entry = entries[0];
      if (!entry) return;
      setSize({ width: entry.contentRect.width, height: entry.contentRect.height });
    });
    observer.observe(container);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.round(size.width * dpr));
    canvas.height = Math.max(1, Math.round(size.height * dpr));
    canvas.style.width = `${size.width}px`;
    canvas.style.height = `${size.height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    drawVessel(ctx, size.width, size.height, frame, stentPresent);
  }, [size, frame, stentPresent]);

  return (
    <div aria-label="Vessel visualization" data-testid="vessel-canvas">
      <div className="vessel-frame" ref={containerRef} style={{ width: "100%", height: 220 }}>
        <canvas ref={canvasRef} aria-hidden="true" style={{ display: "block", width: "100%", height: "100%" }} />
      </div>
      <p className="vessel-summary" data-testid="vessel-summary">
        {describeFrame(frame, stentPresent)}
      </p>
      <p className="vessel-caption">
        Schematic educational visualization -- not an anatomically accurate rendering, and not a diagnostic tool.
      </p>
    </div>
  );
}
