/**
 * The patient detail chart: the patient's signal as a solid line, the healthy reference as a dashed
 * line on the same axes, and the gap between them shaded amber or red where the backend's status
 * says the patient is deviating or significantly deviating. For pressure, flow and velocity the lines
 * are per-cardiac-cycle means with a light min-max band, so the pulse shows without the raw sampling
 * noise. Logged alarms sit on the time axis as markers. Threshold lines (from config/alarm_thresholds.json,
 * via the ward summary) are drawn for the deviation metric.
 *
 * It draws on a canvas, so a stream of points costs one redraw per change, not one DOM node per point.
 * The hover readout is an HTML overlay, so moving the pointer never redraws the canvas.
 */
import { useEffect, useMemo, useRef, useState, type PointerEvent as ReactPointerEvent } from "react";

import type { WardThresholds } from "../api/wardTypes";
import { formatElapsed } from "../components/ComparisonPanel";
import { useThemeVersion } from "../theme";
import { levelLabel } from "../thresholdLabels";
import { type AlarmMarker, type ChartPoint, METRICS, type MetricId } from "./series";

export interface SignalChartProps {
  /** The points inside the chosen time window, oldest first. */
  points: ChartPoint[];
  metric: MetricId;
  thresholds: WardThresholds;
  markers: AlarmMarker[];
  /** Describes the chart for screen readers. */
  label: string;
}

const PAD = { left: 60, right: 16, top: 26, bottom: 28 };
const HIT_RADIUS_PX = 9;
const CHART_HEIGHT_PX = 320;

interface Layout {
  width: number;
  height: number;
  t0: number;
  t1: number;
  yMin: number;
  yMax: number;
}

interface Colors {
  patient: string;
  reference: string;
  grid: string;
  axis: string;
  muted: string;
  warn: string;
  danger: string;
}

const FALLBACK_COLORS: Colors = {
  patient: "#ffb27a",
  reference: "#7aa7ff",
  grid: "#22303f",
  axis: "#a2b2c4",
  muted: "#a2b2c4",
  warn: "#f2b84b",
  danger: "#ff6b6b",
};

/** A design token read from the element itself, so the dark monitor scope's values are used. */
function readToken(el: Element, name: string, fallback: string): string {
  try {
    const value = window.getComputedStyle(el).getPropertyValue(name).trim();
    return value || fallback;
  } catch {
    return fallback;
  }
}

function readColors(el: Element): Colors {
  return {
    patient: readToken(el, "--chart-patient", FALLBACK_COLORS.patient),
    reference: readToken(el, "--chart-reference", FALLBACK_COLORS.reference),
    grid: readToken(el, "--chart-grid", FALLBACK_COLORS.grid),
    axis: readToken(el, "--chart-axis", FALLBACK_COLORS.axis),
    muted: readToken(el, "--text-muted", FALLBACK_COLORS.muted),
    warn: readToken(el, "--warn", FALLBACK_COLORS.warn),
    danger: readToken(el, "--danger", FALLBACK_COLORS.danger),
  };
}

/** The value shown on the vertical axis, for a metric: the deviation metric is in percent. */
function valueFormat(metric: MetricId): (v: number) => string {
  const digits = metric === "deviation" ? 0 : metric === "velocity" ? 2 : 1;
  return (v) => `${metric === "deviation" && v > 0 ? "+" : ""}${v.toFixed(digits)}`;
}

/** Y values of both series at one point. */
function valuesAt(point: ChartPoint): [number | null, number | null] {
  return [point.patient, point.reference];
}

function computeLayout(points: ChartPoint[], metric: MetricId, thresholds: WardThresholds, width: number): Layout | null {
  if (points.length === 0 || width <= 0) return null;
  const t0 = points[0].t;
  const t1 = points[points.length - 1].t > t0 ? points[points.length - 1].t : t0 + 1;
  let yMin = Infinity;
  let yMax = -Infinity;
  for (const point of points) {
    for (const v of [point.patient, point.reference, point.patientMin, point.patientMax, point.referenceMin, point.referenceMax]) {
      if (v === null) continue;
      if (v < yMin) yMin = v;
      if (v > yMax) yMax = v;
    }
  }
  if (metric === "deviation") {
    // Keep the healthy baseline and the warning line on screen, with room above the data. The critical
    // line is drawn only when it falls inside this range, so a warning patient is not squashed by it.
    yMin = Math.min(yMin, 0);
    yMax = Math.max(yMax * 1.1, thresholds.warning_deviation_pct * 3);
  }
  if (!Number.isFinite(yMin) || !Number.isFinite(yMax)) {
    yMin = 0;
    yMax = 1;
  }
  if (yMax - yMin < 1e-9) {
    yMin -= 1;
    yMax += 1;
  }
  const pad = (yMax - yMin) * 0.08;
  return { width, height: CHART_HEIGHT_PX, t0, t1, yMin: yMin - pad, yMax: yMax + pad };
}

function xOf(layout: Layout, t: number): number {
  const plotWidth = layout.width - PAD.left - PAD.right;
  return PAD.left + ((t - layout.t0) / (layout.t1 - layout.t0)) * plotWidth;
}

function yOf(layout: Layout, v: number): number {
  const plotHeight = layout.height - PAD.top - PAD.bottom;
  return PAD.top + ((layout.yMax - v) / (layout.yMax - layout.yMin)) * plotHeight;
}

/** The point whose time is nearest to a pixel x, by binary search over the sorted points. */
function nearestIndex(layout: Layout, points: ChartPoint[], x: number): number {
  const plotWidth = layout.width - PAD.left - PAD.right;
  const t = layout.t0 + ((x - PAD.left) / plotWidth) * (layout.t1 - layout.t0);
  let lo = 0;
  let hi = points.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (points[mid].t < t) lo = mid + 1;
    else hi = mid;
  }
  if (lo > 0 && Math.abs(points[lo - 1].t - t) < Math.abs(points[lo].t - t)) return lo - 1;
  return lo;
}

/** A filled band between a lower and an upper value across the points, where both exist. */
function drawBand(
  ctx: CanvasRenderingContext2D,
  layout: Layout,
  points: ChartPoint[],
  lower: (p: ChartPoint) => number | null,
  upper: (p: ChartPoint) => number | null,
  color: string
) {
  ctx.globalAlpha = 0.16;
  ctx.fillStyle = color;
  ctx.beginPath();
  let started = false;
  for (const point of points) {
    const hi = upper(point);
    if (hi === null) continue;
    const x = xOf(layout, point.t);
    if (!started) {
      ctx.moveTo(x, yOf(layout, hi));
      started = true;
    } else {
      ctx.lineTo(x, yOf(layout, hi));
    }
  }
  for (let i = points.length - 1; i >= 0; i -= 1) {
    const lo = lower(points[i]);
    if (lo === null) continue;
    ctx.lineTo(xOf(layout, points[i].t), yOf(layout, lo));
  }
  ctx.closePath();
  if (started) ctx.fill();
  ctx.globalAlpha = 1;
}

function draw(
  ctx: CanvasRenderingContext2D,
  layout: Layout,
  points: ChartPoint[],
  metric: MetricId,
  thresholds: WardThresholds,
  markers: AlarmMarker[],
  colors: Colors,
  dpr: number
) {
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, layout.width, layout.height);
  ctx.font = "12px system-ui, sans-serif";
  ctx.textBaseline = "middle";

  // Horizontal grid and value labels.
  const format = valueFormat(metric);
  ctx.strokeStyle = colors.grid;
  ctx.fillStyle = colors.axis;
  ctx.lineWidth = 1;
  ctx.textAlign = "right";
  for (let i = 0; i <= 4; i += 1) {
    const v = layout.yMin + ((layout.yMax - layout.yMin) * i) / 4;
    const y = yOf(layout, v);
    ctx.beginPath();
    ctx.moveTo(PAD.left, y);
    ctx.lineTo(layout.width - PAD.right, y);
    ctx.stroke();
    ctx.fillText(format(v), PAD.left - 8, y);
  }

  // Time axis labels (simulated time).
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  for (let i = 0; i <= 5; i += 1) {
    const t = layout.t0 + ((layout.t1 - layout.t0) * i) / 5;
    ctx.fillText(formatElapsed(t), xOf(layout, t), layout.height - PAD.bottom + 8);
  }

  // Threshold lines (deviation only). A line outside the plotted range is not drawn.
  if (metric === "deviation") {
    const lines: Array<{ pct: number; color: string; label: string }> = [
      { pct: thresholds.warning_deviation_pct, color: colors.warn, label: `warning +${thresholds.warning_deviation_pct}%` },
      { pct: thresholds.critical_deviation_pct, color: colors.danger, label: `critical +${thresholds.critical_deviation_pct}%` },
    ];
    ctx.setLineDash([5, 4]);
    ctx.lineWidth = 1.25;
    ctx.textAlign = "left";
    ctx.textBaseline = "bottom";
    for (const line of lines) {
      if (line.pct < layout.yMin || line.pct > layout.yMax) continue;
      const y = yOf(layout, line.pct);
      ctx.strokeStyle = line.color;
      ctx.beginPath();
      ctx.moveTo(PAD.left, y);
      ctx.lineTo(layout.width - PAD.right, y);
      ctx.stroke();
      ctx.fillStyle = line.color;
      ctx.fillText(line.label, PAD.left + 4, y - 2);
    }
    ctx.setLineDash([]);
  }

  // Min-max bands for the cardiac-cycle metrics, light, behind the lines.
  if (metric !== "deviation") {
    drawBand(ctx, layout, points, (p) => p.patientMin, (p) => p.patientMax, colors.patient);
    drawBand(ctx, layout, points, (p) => p.referenceMin, (p) => p.referenceMax, colors.reference);
  }

  // Shaded gap between patient and reference, coloured by the backend's status at each point.
  for (let i = 1; i < points.length; i += 1) {
    const [pa, ra] = valuesAt(points[i - 1]);
    const [pb, rb] = valuesAt(points[i]);
    if (pa === null || ra === null || pb === null || rb === null) continue;
    const status = points[i].status;
    const fill = status === "significantly deviating" ? colors.danger : status === "deviating" ? colors.warn : null;
    if (fill === null) continue;
    ctx.globalAlpha = 0.22;
    ctx.fillStyle = fill;
    ctx.beginPath();
    ctx.moveTo(xOf(layout, points[i - 1].t), yOf(layout, pa));
    ctx.lineTo(xOf(layout, points[i].t), yOf(layout, pb));
    ctx.lineTo(xOf(layout, points[i].t), yOf(layout, rb));
    ctx.lineTo(xOf(layout, points[i - 1].t), yOf(layout, ra));
    ctx.closePath();
    ctx.fill();
  }
  ctx.globalAlpha = 1;

  // The two lines: reference dashed, patient solid.
  const strokeSeries = (index: 0 | 1, color: string, dash: number[], width: number) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.beginPath();
    let open = false;
    for (const point of points) {
      const v = valuesAt(point)[index];
      if (v === null) {
        open = false;
        continue;
      }
      const x = xOf(layout, point.t);
      const y = yOf(layout, v);
      if (open) ctx.lineTo(x, y);
      else ctx.moveTo(x, y);
      open = true;
    }
    ctx.stroke();
    ctx.setLineDash([]);
  };
  strokeSeries(1, colors.reference, [6, 4], 1.75);
  strokeSeries(0, colors.patient, [], 2);

  // Alarm markers along the top of the plot: filled for active, hollow for resolved.
  ctx.lineWidth = 1.5;
  for (const marker of markers) {
    if (marker.t < layout.t0 || marker.t > layout.t1) continue;
    const x = xOf(layout, marker.t);
    const color = marker.level === "critical" ? colors.danger : colors.warn;
    ctx.beginPath();
    ctx.moveTo(x, 4);
    ctx.lineTo(x + 6, 14);
    ctx.lineTo(x - 6, 14);
    ctx.closePath();
    if (marker.resolved) {
      ctx.strokeStyle = color;
      ctx.stroke();
    } else {
      ctx.fillStyle = color;
      ctx.fill();
    }
  }
}

export function SignalChart({ points, metric, thresholds, markers, label }: SignalChartProps) {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [width, setWidth] = useState(0);
  const [hover, setHover] = useState<{ x: number; index: number; marker: AlarmMarker | null } | null>(null);
  const themeVersion = useThemeVersion();

  // Track the container's width so the canvas is drawn at the size it is shown.
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const measure = () => setWidth(el.clientWidth);
    measure();
    if (typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const layout = useMemo(() => computeLayout(points, metric, thresholds, width), [points, metric, thresholds, width]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const el = wrapRef.current;
    if (!canvas || !el || !layout) return;
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.round(layout.width * dpr);
    canvas.height = Math.round(layout.height * dpr);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    draw(ctx, layout, points, metric, thresholds, markers, readColors(el), dpr);
  }, [layout, points, metric, thresholds, markers, themeVersion]);

  function onPointerMove(event: ReactPointerEvent<HTMLCanvasElement>) {
    if (!layout || points.length === 0) return;
    const rect = event.currentTarget.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    const marker =
      y < PAD.top
        ? (markers.find((m) => m.t >= layout.t0 && m.t <= layout.t1 && Math.abs(xOf(layout, m.t) - x) <= HIT_RADIUS_PX) ?? null)
        : null;
    setHover({ x, index: nearestIndex(layout, points, x), marker });
  }

  const hoverPoint = hover && layout ? points[hover.index] : null;
  const unit = METRICS.find((m) => m.id === metric)?.unit ?? "";

  return (
    <div className="signal-chart" ref={wrapRef} data-testid="signal-chart" data-metric={metric}>
      {points.length > 0 ? (
        <canvas
          ref={canvasRef}
          role="img"
          aria-label={label}
          style={{ width: layout?.width ?? 0, height: CHART_HEIGHT_PX, display: "block" }}
          onPointerMove={onPointerMove}
          onPointerLeave={() => setHover(null)}
        />
      ) : (
        <p className="signal-chart-empty" data-testid="signal-chart-empty">
          Waiting for the first readings. The chart fills as the simulation streams.
        </p>
      )}

      {hover && hoverPoint && layout && <div className="signal-chart-cursor" style={{ left: hover.x }} aria-hidden="true" />}
      {hover && hoverPoint && layout && hover.marker === null && (
        <div className="signal-chart-tip" style={{ left: Math.min(hover.x + 12, (layout.width || 0) - 200) }} role="status">
          <strong>{formatElapsed(hoverPoint.t)}</strong>
          <span>
            Patient: {hoverPoint.patient === null ? "--" : format(hoverPoint.patient, metric)} {unit}
            {hoverPoint.patientMin !== null && hoverPoint.patientMax !== null && hoverPoint.patientMin !== hoverPoint.patientMax
              ? ` (${format(hoverPoint.patientMin, metric)} to ${format(hoverPoint.patientMax, metric)})`
              : ""}
          </span>
          <span>
            Healthy: {hoverPoint.reference === null ? "--" : format(hoverPoint.reference, metric)} {unit}
          </span>
          <span>Status: {hoverPoint.status}</span>
        </div>
      )}
      {hover && hover.marker && layout && (
        <div className="signal-chart-tip" style={{ left: Math.min(hover.x + 12, (layout.width || 0) - 240) }} role="status">
          <strong>{hover.marker.level === "critical" ? "Critical" : "Warning"} alarm</strong>
          <span>{hover.marker.cause}</span>
          <span>Raised {new Date(hover.marker.raised_at).toLocaleTimeString()}</span>
          <span>{hover.marker.resolved ? "Resolved" : "Active"}</span>
          <span className="signal-chart-tip-note">{levelLabel(hover.marker.level, thresholds)}</span>
        </div>
      )}
    </div>
  );
}

/** Formats a metric value the way the axis does. */
function format(value: number, metric: MetricId): string {
  return valueFormat(metric)(value);
}
