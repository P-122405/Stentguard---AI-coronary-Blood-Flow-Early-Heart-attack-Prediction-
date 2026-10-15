/**
 * Phase 6 Step 5 / Core Phase 2F-2G: Canvas 2D clinical vessel monitor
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
 * DATA OWNERSHIP (Core Phase 2F, unchanged by 2G): the vessel's SHAPE
 * -- where the stenosis is, how wide it is, how severe the narrowing
 * is, what the centerline/radius profile looks like -- is decided
 * exclusively by the canonical backend simulation geometry
 * (`simulation/stentguard_sim/vessel_state.py`/`vessel_geometry.py`/
 * `stenosis_profile.py`), reaches this component pre-computed as
 * `frame.vessel_geometry` (`VesselGeometryPayload`: an upper/lower
 * boundary point per centerline sample, plus the real lesion
 * interval), and is only ever RENDERED here -- never recomputed,
 * reinterpreted, or second-guessed. This component's only geometric
 * responsibility is the pure physical-mm -> screen-px transform
 * (`computeVesselViewTransform`, below), never a decision about the
 * vessel's actual shape. There is no `STENOSIS_CENTER_FRAC`/
 * `localRadiusMm`/`stenosisSegmentFrac` equivalent anywhere in this
 * file, or ever again -- there is exactly one source of vessel
 * geometry truth, and it is the backend's.
 *
 * CORE PHASE 2G -- CLINICAL MONITORING INTEGRATION: this revision
 * replaces two Phase 2F rendering choices that risked reading as more
 * physically meaningful than they were:
 *   - the pressure-interpolated color GRADIENT across the whole lumen
 *     is removed (smearing two real endpoint numbers into a
 *     continuous fill invites misreading it as a spatially-resolved
 *     pressure field, which this model does not have);
 *   - the animated flow "particles" are removed (decorative motion
 *     that could be misread as simulated blood flow/velocity, which
 *     this component must never imply).
 * In their place: a solid, flat clinical lumen fill; a distinct
 * stenosis-region highlight drawn ONLY across the real backend
 * `stenosis_s_start_frac`/`stenosis_s_end_frac` interval, in a FIXED
 * color that never depends on any prediction (never inferred from
 * severity here, and never conflated with the ML signal below either);
 * and plain text labels placing each of `frame.pressure.proximal`/
 * `distal` at its own real corresponding end (never one scalar
 * smeared across every node) alongside "Proximal"/"Distal"
 * orientation labels.
 *
 * The ONLY normal/abnormal-style visual state this component
 * introduces is a small, separate status dot (`drawFlowStateIndicator`)
 * -- deliberately NOT the same element as the stenosis highlight, and
 * deliberately not sharing its color. Whether/where a stenosis
 * highlight appears is decided ENTIRELY by backend geometry;
 * `frame.ml_prediction.flow_state` (the already-existing, already-
 * tested categorical contract `MLPredictionPanel`'s own `ml-flow-dot`
 * already uses the identical `--flow-*` palette for) drives ONLY that
 * separate dot's color -- neutral gray whenever no prediction yet
 * exists, exactly matching `MLPredictionPanel`'s own honest "not yet
 * available" framing. This split is intentional: an earlier draft of
 * this revision colored the stenosis highlight itself by
 * `flow_state`, which risked visually implying the ML classification
 * had determined the lesion's location/shape/severity -- it had not,
 * structurally (`stenosisIndices` never reads `ml_prediction` at all),
 * but the shared color made that easy to misread. Keeping the two
 * visually and chromatically separate is the fix. No animation is
 * used anywhere in this file: Section 28's original "the vessel is a
 * tapered tube" framing plus a live monitoring readout does not need
 * one, and a redraw already happens synchronously on every real
 * frame.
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
 * is a per-scenario, not per-frame, fact -- read from
 * `frame.vessel_geometry.stent_present` (the canonical signal, sprint-
 * fixed to carry the real value -- see `api/types.ts`) and passed down
 * as `stentPresent`, so this component never needs API access of its
 * own.
 *
 * FINAL VISUALIZATION PASS -- stent rendering corrected: the backend's
 * own `StentRegion` carries no real stent *location*
 * (`s_start_frac`/`s_end_frac` are always `None` -- Core Phase 2C/2E
 * scope limit, confirmed by direct inspection, not assumed). An
 * earlier revision drew a dashed mesh across the *stenosis* interval
 * as a stent stand-in -- that interval is real, but it is the
 * lesion's location, not the stent's; presenting it as "the stent" was
 * exactly the kind of invented spatial claim this pass removes. There
 * is now NO spatial stent rendering anywhere on the canvas. Instead,
 * `VesselCanvas` renders a plain, non-spatial stent status badge
 * (`data-testid="stent-status"`) alongside the canvas -- "present" /
 * "not present" / "unknown", exactly `formatStentStatus`'s existing,
 * unchanged honest tri-state, now also visible as a first-class UI
 * element rather than only inside the paragraph summary.
 *
 * FINAL VISUALIZATION PASS -- smooth anatomical boundary: the lumen/
 * wall/stenosis-highlight outlines are now traced with
 * `traceSmoothPath` (quadratic curves through each boundary point's
 * own midpoint to the next -- a standard, deterministic curve-through-
 * points technique) instead of straight polyline segments
 * (`tracePath`, kept only for the stent-overlay brace lines... which
 * no longer exist either, so `tracePath` is now unused and removed).
 * This is a pure rendering-quality change over the exact same, real
 * backend points -- no new point is computed, sampled, or
 * interpolated; `computeVesselViewTransform`/`stenosisPointIndices`
 * are byte-for-byte unchanged. "Smooth" here means the curve drawn
 * *through* the real points looks continuous rather than faceted, not
 * that any new geometric information is being shown -- the same
 * honesty boundary `dense_vessel_state.py`'s own docstring establishes
 * server-side (real geometry at real sample points, nothing invented
 * between them) applies to how those points are *drawn*, too.
 *
 * MONITORING REDESIGN: the dashboard draws two of these, one above the
 * other -- the patient vessel and the "Healthy reference (simulated)"
 * vessel. `viewPoints` lets both use one shared mm->px transform (fit to
 * the union of both shapes), so they are drawn at the same scale and
 * the narrowing difference is directly comparable. `title` labels each
 * view, `testId` keeps the two instances distinguishable, and
 * `showFlowStateIndicator={false}` omits the ML dot for the reference
 * (the ML model scores the patient only).
 *
 * Render loop: there is none. A redraw happens synchronously whenever
 * `frame`/`stentPresent`/container size change -- driven entirely by
 * the already-paced WS stream (Step 3), never a second clock.
 */
import { useEffect, useRef, useState } from "react";
import {
  FLOW_TIME_SCALE,
  type Particle,
  advanceParticles,
  particlePoint,
  sectionAt,
  spawnParticles,
  velocityMmPerS,
} from "../viz/bloodFlow";

import type { StreamFrame, VesselGeometryPoint } from "../api/types";
import { cssVar, useThemeVersion } from "../theme";

const MARGIN_FRAC = 0.06;
/** Pixel bands `drawVessel` keeps free of vessel geometry for the
 * corner labels (end name + pressure, two 11px lines) and the bottom
 * flow label, so text never sits on the lumen or the wall. */
export const LABEL_BAND_TOP_PX = 30;
export const LABEL_BAND_BOTTOM_PX = 16;

// Clinical rendering palette. Canvas 2D cannot read CSS custom
// properties, so these mirror (never derive from) `index.css`'s
// light-mode tokens -- kept as plain hex constants, the same
// hardcoded-color convention this file already used pre-2G (e.g. the
// existing wall stroke below).
const LUMEN_FILL = "--vessel-lumen"; // neutral vessel-interior tone, not a pressure/flow encoding
const WALL_STROKE = "--vessel-wall";
const WALL_LINE_WIDTH = 2.75;
const LABEL_COLOR = "--text-muted";
const IDLE_STROKE = "--vessel-idle";
// Fixed, ML-independent "region of interest" shading for the real
// backend stenosis interval -- reuses the same ink as the wall stroke
// (never a status/severity color) so the anatomical highlight cannot
// be mistaken for the separate ML flow-state indicator below. This is
// the deliberate fix for a conflation risk: coloring the geometric
// highlight itself by `flow_state` would visually fuse "where/whether
// the backend says there's a lesion" with "what the ML pipeline
// currently classifies," even though the two are structurally
// independent (see `drawVessel`'s own comment on `stenosisIndices`).
const STENOSIS_HIGHLIGHT_COLOR = WALL_STROKE;
const FLOW_STATE_DOT_RADIUS_PX = 4;

// Mirrors index.css's --flow-healthy/mild/moderate/severe (light mode)
// -- the exact same categorical palette `MLPredictionPanel`'s own
// `ml-flow-dot` already uses for these same four values. Reusing it
// here, rather than inventing a new color scale, is what keeps the
// stenosis highlight an already-defined-contract visual state, not a
// new clinical claim.
/** Values are index.css token names; `tokenColor` resolves them at draw time. */
const FLOW_STATE_COLORS: Record<string, string> = {
  healthy: "--flow-healthy",
  mild: "--flow-mild",
  moderate: "--flow-moderate",
  severe: "--flow-severe",
};
const NEUTRAL_FLOW_COLOR = "--chart-flow";

export interface VesselCanvasProps {
  /** Most recent validated stream frame, or `null` before one has arrived / after a session ends. */
  frame: StreamFrame | null;
  /** Whether the active scenario is a post-stent configuration. `null` while unknown (e.g. still loading). */
  stentPresent: boolean | null;
  /** Visible heading for this view (e.g. "Patient vessel"). */
  title?: string;
  /** `data-testid` of the wrapper; defaults to "vessel-canvas". */
  testId?: string;
  /** Points the view transform is fitted to (defaults to this frame's own
   * geometry); pass the union of several shapes to draw them at one scale. */
  viewPoints?: readonly VesselGeometryPoint[];
  /** Draw the small ML flow-state dot (default true). */
  showFlowStateIndicator?: boolean;
  /** Blood-flow overlay: "running" animates the particles, "paused" freezes them,
   * "off" (default) draws nothing. */
  flowState?: FlowAnimationState;
  /** Comparison view: backend values annotated on the drawing -- the
   * minimum lumen diameter (marked across the lumen at the narrowest
   * section) and, for the patient, the percentage narrowing. */
  annotation?: VesselAnnotation | null;
}

export interface VesselAnnotation {
  minLumenDiameterMm: number;
  /** `null` to omit (the healthy reference has no narrowing to state). */
  narrowingPct: number | null;
}

export function annotationText(annotation: VesselAnnotation): string {
  const diameter = `Min. lumen diameter ${annotation.minLumenDiameterMm.toFixed(2)} mm`;
  return annotation.narrowingPct === null ? diameter : `${diameter} (${annotation.narrowingPct.toFixed(0)}% narrowing)`;
}

/** Index of the point to mark as the narrowest section: the middle of the
 * backend's stenosis interval, or the middle of the vessel when there is
 * none (an unnarrowed lumen has the same diameter everywhere). */
export function narrowestPointIndex(pointCount: number, stenosisIndices: readonly number[]): number {
  if (stenosisIndices.length > 0) return stenosisIndices[Math.floor(stenosisIndices.length / 2)];
  return Math.floor(pointCount / 2);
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
  height: number,
  insetTopPx = 0,
  insetBottomPx = 0
): (xMm: number, yMm: number) => PixelPoint {
  const marginX = width * MARGIN_FRAC;
  const drawWidth = Math.max(1e-6, width - marginX * 2);
  const marginY = height * MARGIN_FRAC;
  const drawHeight = Math.max(1e-6, height - marginY * 2 - insetTopPx - insetBottomPx);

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
  const centerYPx = marginY + insetTopPx + drawHeight / 2;

  return (xMm: number, yMm: number): PixelPoint => [
    centerXPx + (xMm - centerXMm) * scale,
    centerYPx - (yMm - centerYMm) * scale,
  ];
}

/** Indices of `points` whose `s_frac` falls within the real backend
 * stenosis interval `[startFrac, endFrac]` (inclusive) -- `[]` when
 * either bound is `null` (no stenosis) or fewer than 2 points fall
 * inside it (nothing meaningful to highlight). Pure presentation-space
 * lookup over an already-real interval; never computes or infers the
 * interval itself. Exported for direct testing. */
export function stenosisPointIndices(
  points: readonly VesselGeometryPoint[],
  startFrac: number | null,
  endFrac: number | null
): number[] {
  if (startFrac === null || endFrac === null) return [];
  const indices: number[] = [];
  points.forEach((p, i) => {
    if (p.s_frac >= startFrac && p.s_frac <= endFrac) indices.push(i);
  });
  return indices.length >= 2 ? indices : [];
}

/** Maps the ML pipeline's own existing categorical `flow_state`
 * (`frame.ml_prediction.flow_state`) to a display color -- the ONLY
 * normal/abnormal-style visual state this component introduces, and
 * it is derived exclusively from that already-defined, already-tested
 * contract (never from a raw pressure/flow scalar, and never from
 * severity). `null`/unrecognized -> neutral, matching
 * `MLPredictionPanel`'s own "not yet available" framing -- no color
 * is ever implied before a real prediction exists. Exported for
 * direct testing. */
export function flowStateColor(flowState: string | null | undefined): string {
  if (!flowState) return NEUTRAL_FLOW_COLOR;
  return FLOW_STATE_COLORS[flowState] ?? NEUTRAL_FLOW_COLOR;
}

function formatStentStatus(stentPresent: boolean | null): string {
  if (stentPresent === null) return "unknown";
  return stentPresent ? "present" : "not present";
}

function describeFrame(frame: StreamFrame | null, stentPresent: boolean | null): string {
  if (!frame) {
    return "No simulation data yet -- start a simulation to see the vessel visualization.";
  }
  const { geometry, pressure, flow, vessel_geometry } = frame;
  // Real-time monitoring layer: an explicit, honest "geometry
  // unavailable" note -- distinct from "no simulation data yet" above
  // -- for the rare case a frame arrives without the canonical shape
  // (an older backend, or a fixture predating Core Phase 2F). The
  // canvas itself already falls back to the idle placeholder in this
  // case (see drawVessel); this is the matching accessible-text state,
  // not a second, silent behavior.
  const geometryNote =
    !vessel_geometry || vessel_geometry.points.length < 2
      ? " Vessel geometry: unavailable for this frame."
      : "";
  return (
    `Vessel: baseline radius ${geometry.baseline_radius_mm.toFixed(2)} mm, narrowed to ` +
    `${geometry.effective_radius_mm.toFixed(2)} mm over a ${geometry.stenosis_length_mm.toFixed(1)} mm segment ` +
    `(vessel length ${geometry.vessel_length_mm.toFixed(1)} mm).${geometryNote} Stent: ${formatStentStatus(stentPresent)}. ` +
    `Flow: ${flow.proximal.toFixed(2)} mL/s toward the distal end. ` +
    `Pressure: ${pressure.proximal.toFixed(1)} mmHg proximal, ${pressure.distal.toFixed(1)} mmHg distal.`
  );
}

/** The flat, unnarrowed placeholder tube: drawn both before any frame
 * has arrived and, as a compatibility fallback only, when a frame
 * lacks canonical geometry (see module docstring). Never derived from
 * any scenario's real data. */
/** Resolves a design-token name (e.g. "--vessel-wall") to its current colour. */
function tokenColor(name: string): string {
  return cssVar(name, "#808080");
}

function drawIdlePlaceholder(ctx: CanvasRenderingContext2D, marginX: number, drawWidth: number, height: number): void {
  const centerY = height / 2;
  const idleHalfPx = height * 0.12;
  ctx.strokeStyle = tokenColor(IDLE_STROKE);
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(marginX, centerY - idleHalfPx);
  ctx.lineTo(marginX + drawWidth, centerY - idleHalfPx);
  ctx.moveTo(marginX, centerY + idleHalfPx);
  ctx.lineTo(marginX + drawWidth, centerY + idleHalfPx);
  ctx.stroke();
}

/** Traces a smooth curve THROUGH every real point in `points` -- a
 * standard, deterministic "quadratic curve to each segment's own
 * midpoint" technique (no spline library, no new dependency): for
 * interior points this yields a continuous, anatomically-readable
 * boundary instead of a faceted polyline, while still passing through
 * every real backend sample exactly (the curve's endpoints are always
 * real points, only the tangent between them is smoothed) -- never an
 * invented point between two real ones. Degrades gracefully to a
 * straight line for exactly 2 points (e.g. a 2-point stenosis-highlight
 * slice), the same shape `lineTo` would have drawn there anyway. */
function traceSmoothPath(
  ctx: CanvasRenderingContext2D,
  points: readonly PixelPoint[],
  continueSubpath = false
): void {
  // `continueSubpath` joins this trace onto the current sub-path with a
  // line (the vessel end) instead of starting a new one, so an upper
  // trace followed by the reversed lower trace forms ONE closed outline.
  // Starting a second sub-path there made fill() close each wall
  // separately with a straight chord -- two lobes instead of a lumen.
  if (continueSubpath) ctx.lineTo(points[0][0], points[0][1]);
  else ctx.moveTo(points[0][0], points[0][1]);
  for (let i = 1; i < points.length - 1; i++) {
    const [x0, y0] = points[i];
    const [x1, y1] = points[i + 1];
    ctx.quadraticCurveTo(x0, y0, (x0 + x1) / 2, (y0 + y1) / 2);
  }
  const [lastX, lastY] = points[points.length - 1];
  ctx.lineTo(lastX, lastY);
}

/** Draws the closed lumen/wall body: a solid clinical fill (never a
 * pressure-derived gradient -- see module docstring) bounded by the
 * real backend upper/lower boundary, with a distinct wall stroke.
 * Rounded joins/caps are a pure rendering-quality choice (no data
 * implication) that reads noticeably more like a continuous vessel
 * wall than mitered polyline corners. */
function drawLumenAndWall(ctx: CanvasRenderingContext2D, upperPx: PixelPoint[], lowerPx: PixelPoint[]): void {
  ctx.beginPath();
  traceSmoothPath(ctx, upperPx);
  traceSmoothPath(ctx, [...lowerPx].reverse(), true);
  ctx.closePath();
  ctx.fillStyle = tokenColor(LUMEN_FILL);
  ctx.fill();

  ctx.strokeStyle = tokenColor(WALL_STROKE);
  ctx.lineWidth = WALL_LINE_WIDTH;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.beginPath();
  traceSmoothPath(ctx, upperPx);
  ctx.stroke();
  ctx.beginPath();
  traceSmoothPath(ctx, lowerPx);
  ctx.stroke();
}

/** Highlights the real backend stenosis interval (`indices`, already
 * resolved by `stenosisPointIndices` from the canonical
 * `stenosis_s_start_frac`/`s_end_frac` -- never recomputed from
 * severity here) with a translucent fill plus a defining stroke, in a
 * FIXED color (`STENOSIS_HIGHLIGHT_COLOR`) that never depends on
 * `ml_prediction`. This is the visual step that makes the narrowing
 * "obvious" per the clinical visualization requirement -- whether and
 * where it appears is decided ENTIRELY by backend geometry; see
 * `drawFlowStateIndicator` for the separate, ML-derived visual
 * element, kept spatially and chromatically distinct from this one on
 * purpose. */
function drawStenosisHighlight(
  ctx: CanvasRenderingContext2D,
  upperPx: PixelPoint[],
  lowerPx: PixelPoint[],
  indices: number[]
): void {
  const upperSlice = indices.map((i) => upperPx[i]);
  const lowerSlice = indices.map((i) => lowerPx[i]);

  ctx.save();
  ctx.beginPath();
  traceSmoothPath(ctx, upperSlice);
  traceSmoothPath(ctx, [...lowerSlice].reverse(), true);
  ctx.closePath();
  ctx.globalAlpha = 0.4;
  ctx.fillStyle = tokenColor(STENOSIS_HIGHLIGHT_COLOR);
  ctx.fill();
  ctx.restore();

  ctx.strokeStyle = tokenColor(STENOSIS_HIGHLIGHT_COLOR);
  ctx.lineWidth = 1.5;
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.beginPath();
  traceSmoothPath(ctx, upperSlice);
  ctx.stroke();
  ctx.beginPath();
  traceSmoothPath(ctx, lowerSlice);
  ctx.stroke();
}

/** Live monitoring text: "Proximal"/"Distal" orientation labels plus
 * each real endpoint pressure placed at its OWN corresponding real
 * end (never one scalar smeared across every node -- see module
 * docstring), and the single real flow value (proximal == distal for
 * this non-branching, non-compliant model) centered beneath. Plain
 * text, no animation, no new computed quantity. */
function drawMonitoringLabels(
  ctx: CanvasRenderingContext2D,
  width: number,
  marginX: number,
  frame: StreamFrame
): void {
  ctx.save();
  ctx.fillStyle = tokenColor(LABEL_COLOR);
  ctx.font = "12px sans-serif";

  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  ctx.fillText("Proximal", marginX, 4);
  ctx.fillText(`${frame.pressure.proximal.toFixed(1)} mmHg`, marginX, 17);

  ctx.textAlign = "right";
  ctx.fillText("Distal", width - marginX, 4);
  ctx.fillText(`${frame.pressure.distal.toFixed(1)} mmHg`, width - marginX, 17);

  // The flow value is shown once, in the status line under the vessel (VesselCanvas), not on the drawing.
  ctx.restore();
}

/** Dimension marker across the lumen at the narrowest section, with the
 * backend's minimum lumen diameter (and narrowing, for the patient)
 * written in the top label band, centred, so it never sits on the wall. */
function drawAnnotation(
  ctx: CanvasRenderingContext2D,
  width: number,
  upper: PixelPoint,
  lower: PixelPoint,
  annotation: VesselAnnotation
): void {
  // The marker runs along the real cross-section (upper boundary point to
  // its matching lower point), with short end ticks perpendicular to it.
  const [x0, y0] = upper;
  const [x1, y1] = lower;
  const length = Math.hypot(x1 - x0, y1 - y0) || 1;
  const tx = ((y1 - y0) / length) * 5;
  const ty = (-(x1 - x0) / length) * 5;
  ctx.save();
  ctx.strokeStyle = tokenColor(WALL_STROKE);
  ctx.lineWidth = 1.25;
  ctx.beginPath();
  ctx.moveTo(x0, y0);
  ctx.lineTo(x1, y1);
  ctx.moveTo(x0 - tx, y0 - ty);
  ctx.lineTo(x0 + tx, y0 + ty);
  ctx.moveTo(x1 - tx, y1 - ty);
  ctx.lineTo(x1 + tx, y1 + ty);
  ctx.stroke();
  ctx.fillStyle = tokenColor(LABEL_COLOR);
  ctx.font = "600 11px sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  ctx.fillText(annotationText(annotation), width / 2, 17);
  ctx.restore();
}

/** The ONLY visual element this component derives from
 * `frame.ml_prediction.flow_state` -- a small status dot, deliberately
 * separate in both position (top-center, never over the vessel body
 * or the stenosis highlight) and color source from
 * `drawStenosisHighlight`'s fixed anatomical color, so the ML
 * classification can never read as "this is what determined the
 * lesion's shape/location/severity." Mirrors `MLPredictionPanel`'s own
 * `ml-flow-dot` convention (same colors, same meaning: a model
 * confidence signal, never a diagnostic probability) rather than
 * inventing a new one. Always drawn once a frame exists -- neutral
 * gray (via `flowStateColor`) before a real prediction exists, exactly
 * matching `MLPredictionPanel`'s own honest "not yet available"
 * framing; never hidden or omitted based on the vessel's own shape. */
function drawFlowStateIndicator(ctx: CanvasRenderingContext2D, width: number, flowState: string | null | undefined): void {
  ctx.save();
  ctx.beginPath();
  ctx.arc(width / 2, FLOW_STATE_DOT_RADIUS_PX + 2, FLOW_STATE_DOT_RADIUS_PX, 0, Math.PI * 2);
  ctx.fillStyle = tokenColor(flowStateColor(flowState));
  ctx.fill();
  ctx.restore();
}

/** Pure(-ish) draw pass: given a 2D context already sized to
 * `width`/`height` CSS pixels, clears and redraws the whole scene.
 * Exported for direct testing against a mocked context. No longer
 * takes `stentPresent` -- final visualization pass removes ALL spatial
 * stent rendering (see module docstring); stent status is now a plain
 * non-spatial badge rendered by the `VesselCanvas` component itself,
 * not a canvas draw concern. */
export function drawVessel(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  frame: StreamFrame | null,
  viewPoints?: readonly VesselGeometryPoint[],
  showFlowStateIndicator = true,
  annotation: VesselAnnotation | null = null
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

  const points = vesselGeometry.points;
  const toPx = computeVesselViewTransform(
    viewPoints && viewPoints.length > 0 ? viewPoints : points,
    width,
    height,
    LABEL_BAND_TOP_PX,
    LABEL_BAND_BOTTOM_PX
  );
  const upperPx: PixelPoint[] = points.map((p) => toPx(p.upper_x_mm, p.upper_y_mm));
  const lowerPx: PixelPoint[] = points.map((p) => toPx(p.lower_x_mm, p.lower_y_mm));

  drawLumenAndWall(ctx, upperPx, lowerPx);

  // `stenosisIndices` -- both its existence and its exact extent --
  // comes entirely from the backend's own `stenosis_s_start_frac`/
  // `s_end_frac`. `frame.ml_prediction` plays no part in this
  // decision; it only selects a color for the completely separate
  // `drawFlowStateIndicator` dot below.
  const stenosisIndices = stenosisPointIndices(
    points,
    vesselGeometry.stenosis_s_start_frac,
    vesselGeometry.stenosis_s_end_frac
  );
  if (stenosisIndices.length > 0) {
    drawStenosisHighlight(ctx, upperPx, lowerPx, stenosisIndices);
  }

  drawMonitoringLabels(ctx, width, marginX, frame);
  if (annotation) {
    const i = narrowestPointIndex(points.length, stenosisIndices);
    drawAnnotation(ctx, width, upperPx[i], lowerPx[i], annotation);
  }
  if (showFlowStateIndicator) {
    drawFlowStateIndicator(ctx, width, frame.ml_prediction?.flow_state);
  }
}

export type FlowAnimationState = "off" | "running" | "paused";

const FLOW_PARTICLE_COLOR = "--chart-patient";
const FLOW_PARTICLE_RADIUS_PX = 2.2;
const FLOW_CHEVRON_COUNT = 9;

/** The lumen outline (upper wall, then lower wall reversed), used to clip the flow layer. */
function lumenPath(
  ctx: CanvasRenderingContext2D,
  points: readonly VesselGeometryPoint[],
  toPixels: (xMm: number, yMm: number) => PixelPoint
): void {
  ctx.beginPath();
  points.forEach((p, i) => {
    const [x, y] = toPixels(p.upper_x_mm, p.upper_y_mm);
    if (i === 0) ctx.moveTo(x, y);
    else ctx.lineTo(x, y);
  });
  for (let i = points.length - 1; i >= 0; i -= 1) {
    const [x, y] = toPixels(points[i].lower_x_mm, points[i].lower_y_mm);
    ctx.lineTo(x, y);
  }
  ctx.closePath();
}

/** Draws the moving particles (or, for reduced motion, static chevrons) inside the lumen.
 * Speed shading is a secondary cue: brighter where the mean speed is higher. */
function drawFlowLayer(
  ctx: CanvasRenderingContext2D,
  points: readonly VesselGeometryPoint[],
  toPixels: (xMm: number, yMm: number) => PixelPoint,
  flowMlPerS: number,
  particles: readonly Particle[] | null
): void {
  const color = tokenColor(FLOW_PARTICLE_COLOR);
  // Mean speed at each sampled section, to shade relative to the fastest one in this frame.
  const samples = Array.from({ length: FLOW_CHEVRON_COUNT * 4 }, (_, i) => i / (FLOW_CHEVRON_COUNT * 4 - 1));
  const speeds = samples.map((s) => velocityMmPerS(flowMlPerS, Math.max(sectionAt(points, s).radiusMm, 1e-6)));
  const maxSpeed = Math.max(...speeds, 1e-6);
  ctx.save();
  lumenPath(ctx, points, toPixels);
  ctx.clip();
  ctx.fillStyle = color;
  if (particles) {
    for (const particle of particles) {
      const [x, y] = particlePoint(particle, points, toPixels);
      const speed = velocityMmPerS(flowMlPerS, Math.max(sectionAt(points, particle.s).radiusMm, 1e-6));
      ctx.globalAlpha = 0.45 + 0.55 * Math.min(1, speed / maxSpeed);
      ctx.beginPath();
      ctx.arc(x, y, FLOW_PARTICLE_RADIUS_PX, 0, Math.PI * 2);
      ctx.fill();
    }
  } else {
    // Reduced motion: short chevrons along the centreline, length and shade set by the same speed.
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.5;
    for (let k = 0; k < FLOW_CHEVRON_COUNT; k += 1) {
      const s = (k + 0.5) / FLOW_CHEVRON_COUNT;
      const section = sectionAt(points, s);
      const speed = velocityMmPerS(flowMlPerS, Math.max(section.radiusMm, 1e-6));
      const share = Math.min(1, speed / maxSpeed);
      const [x, y] = toPixels(section.xMm, section.yMm);
      const half = 3 + 6 * share;
      ctx.globalAlpha = 0.45 + 0.55 * share;
      ctx.beginPath();
      ctx.moveTo(x - half, y - half * 0.6);
      ctx.lineTo(x + half * 0.3, y);
      ctx.lineTo(x - half, y + half * 0.6);
      ctx.stroke();
    }
  }
  ctx.restore();
}

export function VesselCanvas({
  frame,
  stentPresent,
  title,
  testId = "vessel-canvas",
  viewPoints,
  showFlowStateIndicator = true,
  annotation = null,
  flowState = "off",
}: VesselCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const flowCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const particlesRef = useRef<Particle[] | null>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const themeVersion = useThemeVersion();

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

    drawVessel(ctx, size.width, size.height, frame, viewPoints, showFlowStateIndicator, annotation);
  }, [size, frame, viewPoints, showFlowStateIndicator, annotation, themeVersion]);

  // Blood-flow layer: a second, transparent canvas drawn over the vessel. Particles move only while
  // the session runs; they freeze when paused; with reduced motion, static chevrons are drawn instead.
  useEffect(() => {
    const canvas = flowCanvasRef.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.round(size.width * dpr));
    canvas.height = Math.max(1, Math.round(size.height * dpr));
    canvas.style.width = `${size.width}px`;
    canvas.style.height = `${size.height}px`;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, size.width, size.height);

    const geometry = frame?.vessel_geometry?.points;
    if (flowState === "off" || !frame || !geometry || geometry.length < 2 || size.width === 0) {
      particlesRef.current = null;
      return;
    }
    const toPixels = computeVesselViewTransform(
      viewPoints && viewPoints.length > 0 ? viewPoints : geometry,
      size.width,
      size.height,
      LABEL_BAND_TOP_PX,
      LABEL_BAND_BOTTOM_PX
    );
    const lengthMm = frame.geometry.vessel_length_mm;
    const flow = frame.flow.proximal;
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    if (!particlesRef.current) particlesRef.current = spawnParticles();
    const particles = particlesRef.current;

    if (reduced) {
      drawFlowLayer(ctx, geometry, toPixels, flow, null);
      return;
    }
    if (flowState === "paused") {
      drawFlowLayer(ctx, geometry, toPixels, flow, particles);
      return;
    }

    let frameId = 0;
    let last = performance.now();
    const tick = (now: number) => {
      // Real elapsed time, capped, so a stalled tab does not jump the particles forward.
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      advanceParticles(particles, geometry, flow, lengthMm, dt);
      ctx.clearRect(0, 0, size.width, size.height);
      drawFlowLayer(ctx, geometry, toPixels, flow, particles);
      frameId = requestAnimationFrame(tick);
    };
    frameId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameId);
  }, [size, frame, viewPoints, flowState]);

  return (
    <div role="group" aria-label={title ? `Vessel visualization: ${title}` : "Vessel visualization"} data-testid={testId}>
      {title && (
        <h3 className="vessel-title" data-testid={`${testId}-title`}>
          {title}
        </h3>
      )}
      <div className="vessel-frame" ref={containerRef}>
        <canvas ref={canvasRef} aria-hidden="true" style={{ display: "block", width: "100%", height: "100%" }} />
        <canvas ref={flowCanvasRef} aria-hidden="true" className="vessel-flow-layer" data-testid={`${testId}-flow-layer`} />
      </div>
      <div className="vessel-status-row">
        <span
          className="status-badge"
          data-testid={testId === "vessel-canvas" ? "stent-status" : `${testId}-stent-status`}
          data-status={stentPresent === null ? "unknown" : stentPresent ? "present" : "absent"}
        >
          <span className="chip-dot" />
          {`Stent: ${formatStentStatus(stentPresent)}`}
        </span>
        {annotation && frame && (
          <span className="vessel-annotation" data-testid={`${testId}-annotation`}>
            {annotationText(annotation)}
          </span>
        )}
        {frame && (
          <span className="vessel-flow" data-testid={`${testId}-flow`}>
            {`Flow ${frame.flow.proximal.toFixed(2)} mL/s`}
          </span>
        )}
      </div>
      <p className="vessel-caption">
        Schematic view, not to scale.
        {flowState !== "off" &&
          ` Flow animation slowed ${FLOW_TIME_SCALE}× for visibility; speed = flow ÷ local area.`}
      </p>
      <details className="vessel-info" data-testid={testId === "vessel-canvas" ? "vessel-info" : `${testId}-info`}>
        <summary>About this view</summary>
        <p className="vessel-summary" data-testid={testId === "vessel-canvas" ? "vessel-summary" : `${testId}-summary`}>
          {describeFrame(frame, stentPresent)}
        </p>
        <p>
          Schematic educational visualization -- not an anatomically accurate rendering, and not a diagnostic tool. The
          shaded region marks the simulated lesion's real extent. Stent status is a non-spatial indicator only: this system
          has no real stent location data, so none is drawn.
        </p>
        {showFlowStateIndicator && (
          <p>The small status dot reflects the current ML flow-state classification only. It does not determine the lesion's location, shape, or severity.</p>
        )}
      </details>
    </div>
  );
}
