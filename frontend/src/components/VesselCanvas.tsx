/**
 * Phase 6 Step 5: Canvas 2D vessel visualization (Section 28:
 * "Canvas 2D ... the vessel is a tapered tube in cross-section").
 * Purely presentational -- receives the real `StreamFrame` (Step 3's
 * WS contract, reused unmodified from `api/types.ts`) and a
 * `stentPresent` flag as props; has no knowledge of API URLs, session
 * ids, WebSocket mechanics, `useSimulation()`, or any backend
 * implementation detail. All drawn quantities come directly from
 * `frame`/`stentPresent` -- nothing here computes simulation physics
 * or a new metric; see `describeFrame` and the drawing helpers below
 * for exactly what each visual element encodes and why.
 *
 * Stenosis position: the real Phase 2 engine is "one lumped narrowed
 * region," not a spatially resolved geometry -- `backend/app/schemas
 * /scenario.py`'s own docstring confirms Section 12's illustrative
 * `stenosis.location_frac` was never implemented and has no analog
 * anywhere in this system (`StreamFrame.geometry`, `ScenarioConfig`,
 * nor the simulator itself). `STENOSIS_CENTER_FRAC` below is therefore
 * a fixed layout convention for this schematic drawing, not a value
 * derived from any real position data -- documented here rather than
 * silently invented.
 *
 * Stent presence: `StreamFrame` carries no stent field. It is a
 * per-scenario, not per-frame, fact -- `ScenarioConfig.stent.present`
 * (`GET /scenarios/{id}`, already implemented in Phase 5) is the real,
 * existing contract for it; `SimulationPanel` fetches that and passes
 * it down as `stentPresent`, so this component never needs API access
 * of its own.
 *
 * Render loop: there is none. A redraw happens synchronously whenever
 * `frame`/`stentPresent`/container size change -- driven entirely by
 * the already-paced WS stream (Step 3), never a second clock. Flow
 * "particles" are positioned by a deterministic function of the
 * current frame's own `t` and `flow.proximal` (`particlePhase`), never
 * interpolated between frames or advanced independently.
 */
import { useEffect, useRef, useState } from "react";

import type { GeometrySummary, StreamFrame } from "../api/types";

const STENOSIS_CENTER_FRAC = 0.5;
const PARTICLE_COUNT = 5;
const PARTICLE_RADIUS_PX = 3;

export interface VesselCanvasProps {
  /** Most recent validated stream frame, or `null` before one has arrived / after a session ends. */
  frame: StreamFrame | null;
  /** Whether the active scenario is a post-stent configuration. `null` while unknown (e.g. still loading). */
  stentPresent: boolean | null;
}

/** Local vessel radius (mm) at a point `xFrac` (0..1) along the
 * vessel's length -- baseline everywhere except a smooth cosine dip to
 * `effective_radius_mm` across the (schematically centered) stenosis
 * segment. A pure shape-interpolation between two already-real radii
 * over an already-real segment length; not a physics calculation. */
export function localRadiusMm(xFrac: number, geometry: GeometrySummary): number {
  const [start, end] = stenosisSegmentFrac(geometry);
  if (end <= start || xFrac < start || xFrac > end) {
    return geometry.baseline_radius_mm;
  }
  const local = (xFrac - start) / (end - start);
  const narrowing = (1 - Math.cos(local * Math.PI * 2)) / 2; // 0 at both edges, 1 at the segment's center
  return geometry.baseline_radius_mm - narrowing * (geometry.baseline_radius_mm - geometry.effective_radius_mm);
}

/** [start, end] fraction along the vessel spanned by the stenosis
 * segment, centered at `STENOSIS_CENTER_FRAC` (see module docstring). */
export function stenosisSegmentFrac(geometry: GeometrySummary): [number, number] {
  const vesselLength = geometry.vessel_length_mm;
  if (vesselLength <= 0) return [STENOSIS_CENTER_FRAC, STENOSIS_CENTER_FRAC];
  const halfWidthFrac = geometry.stenosis_length_mm / vesselLength / 2;
  return [STENOSIS_CENTER_FRAC - halfWidthFrac, STENOSIS_CENTER_FRAC + halfWidthFrac];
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

  const marginX = width * 0.06;
  const drawWidth = Math.max(0, width - marginX * 2);
  const centerY = height / 2;

  if (!frame) {
    // Idle placeholder: a flat, unnarrowed tube. Illustrative chrome
    // only -- not derived from any scenario's real data.
    const idleHalfPx = height * 0.12;
    ctx.strokeStyle = "#9aa5b1";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(marginX, centerY - idleHalfPx);
    ctx.lineTo(marginX + drawWidth, centerY - idleHalfPx);
    ctx.moveTo(marginX, centerY + idleHalfPx);
    ctx.lineTo(marginX + drawWidth, centerY + idleHalfPx);
    ctx.stroke();
    return;
  }

  const { geometry, pressure, flow, t } = frame;
  const maxRadiusMm = Math.max(geometry.baseline_radius_mm, geometry.effective_radius_mm, 1e-6);
  const pxPerMm = (height * 0.4) / maxRadiusMm;

  const SAMPLES = 48;
  const topPoints: Array<[number, number]> = [];
  const bottomPoints: Array<[number, number]> = [];
  for (let i = 0; i <= SAMPLES; i++) {
    const xFrac = i / SAMPLES;
    const x = marginX + drawWidth * xFrac;
    const radiusPx = localRadiusMm(xFrac, geometry) * pxPerMm;
    topPoints.push([x, centerY - radiusPx]);
    bottomPoints.push([x, centerY + radiusPx]);
  }

  // Filled body: a pressure color gradient between the model's two
  // known real endpoint values (Section 28: "Pressure: color gradient
  // along the vessel wall") -- the model has no continuous spatial
  // pressure field to sample, so this is a rendering interpolation
  // between two real numbers, not a fabricated profile.
  const lo = Math.min(pressure.proximal, pressure.distal);
  const hi = Math.max(pressure.proximal, pressure.distal);
  const gradient = ctx.createLinearGradient(marginX, 0, marginX + drawWidth, 0);
  gradient.addColorStop(0, pressureToColor(pressure.proximal, lo, hi));
  gradient.addColorStop(1, pressureToColor(pressure.distal, lo, hi));

  ctx.beginPath();
  ctx.moveTo(topPoints[0][0], topPoints[0][1]);
  for (const [x, y] of topPoints.slice(1)) ctx.lineTo(x, y);
  for (const [x, y] of [...bottomPoints].reverse()) ctx.lineTo(x, y);
  ctx.closePath();
  ctx.fillStyle = gradient;
  ctx.fill();

  ctx.strokeStyle = "#2b2f36";
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(topPoints[0][0], topPoints[0][1]);
  for (const [x, y] of topPoints.slice(1)) ctx.lineTo(x, y);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(bottomPoints[0][0], bottomPoints[0][1]);
  for (const [x, y] of bottomPoints.slice(1)) ctx.lineTo(x, y);
  ctx.stroke();

  // Stent overlay -- "visual cue only, not a geometric simulation"
  // (Section 28) -- drawn only when the real scenario config says so.
  if (stentPresent) {
    const [segStart, segEnd] = stenosisSegmentFrac(geometry);
    const xStart = marginX + drawWidth * segStart;
    const xEnd = marginX + drawWidth * segEnd;
    const meshHalfPx = localRadiusMm(STENOSIS_CENTER_FRAC, geometry) * pxPerMm;
    ctx.save();
    ctx.strokeStyle = "#6b7280";
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 3]);
    ctx.beginPath();
    ctx.moveTo(xStart, centerY - meshHalfPx);
    ctx.lineTo(xEnd, centerY - meshHalfPx);
    ctx.moveTo(xStart, centerY + meshHalfPx);
    ctx.lineTo(xEnd, centerY + meshHalfPx);
    const braceCount = 4;
    for (let i = 0; i <= braceCount; i++) {
      const x = xStart + ((xEnd - xStart) * i) / braceCount;
      ctx.moveTo(x, centerY - meshHalfPx);
      ctx.lineTo(x, centerY + meshHalfPx);
    }
    ctx.stroke();
    ctx.restore();
  }

  // Flow direction/magnitude: particles moving proximal -> distal
  // (the model's only flow direction), positioned by the frame's own
  // t/flow -- never a second clock, never interpolated.
  ctx.fillStyle = "#1f6feb";
  for (let i = 0; i < PARTICLE_COUNT; i++) {
    const phase = (particlePhase(t, flow.proximal) + i / PARTICLE_COUNT) % 1;
    const x = marginX + drawWidth * phase;
    ctx.beginPath();
    ctx.arc(x, centerY, PARTICLE_RADIUS_PX, 0, Math.PI * 2);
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
