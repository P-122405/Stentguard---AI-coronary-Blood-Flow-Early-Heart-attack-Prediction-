/**
 * Phase 6 Step 6: metrics/time-series visualization (Section 28;
 * Section 42 MVP: "pressure, flow rate, velocity; basic derived
 * metrics"). Purely presentational -- receives the accumulated real
 * `StreamFrame` history and the real `GET /metrics/{session_id}`
 * response as props; has no API, WebSocket, or `useSimulation()`
 * knowledge of its own (mirrors `VesselCanvas`'s Step 5 boundary).
 *
 * Chart implementation: inline SVG, not a chart library (none is in
 * `package.json`). SVG scales responsively via `viewBox`.
 *
 * COMPARISON VIEW: the charts are ordered by what actually separates a
 * stented patient from the "Healthy reference (simulated)":
 *
 *  1. Pressure drop across the vessel -- patient (solid) vs reference
 *     (dashed), axis from 0.
 *  2. Velocity at the narrowest section -- same convention, axis from 0.
 *  3. Deviation from healthy -- the backend's pressure-drop ratio on a
 *     labelled log axis, with the two status thresholds as labelled
 *     lines and the three status bands shaded and named, plus the
 *     reference at 1.0.
 *  4. Absolute pressure -- kept, below the difference charts, on a data
 *     axis with a drawn axis break (it does not start at 0) and a caption
 *     saying how little the absolute pressures differ.
 *  5. Flow -- ONE line: flow is the imposed input of this 0D model, the
 *     same for patient and reference, so two overlapping lines would
 *     imply a comparison that does not exist.
 *
 * Every number plotted or read out is a backend value from the frame
 * (`comparison.*`, `velocity`, `reference.*`); nothing is derived here.
 * Every chart has a y-axis title with units, a time axis, a legend whose
 * swatch reproduces the line style (so colour is never the only cue),
 * and current-value readouts for patient and reference.
 *
 * The session-metrics table compares the patient (`SessionMetrics`) with
 * the healthy reference (`SessionMetrics.reference`) row by row, with a
 * Difference column (patient minus reference).
 */
import { useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";

import type { ComparisonSummary, SessionMetrics, StreamFrame } from "../api/types";
import type { SessionTrace, StatusChange } from "../hooks/useSessionTrace";
import { PROGRESSION_LABEL } from "../progression";

const CHART_WIDTH = 600;
const CHART_HEIGHT = 210;
/** Insets of the plot area inside the SVG: room for tick labels and axis titles. */
const PLOT = { left: 66, right: 16, top: 16, bottom: 40 } as const;
/** Keeps chart labels legible where a data line passes behind them. */
const LABEL_HALO = { paintOrder: "stroke", stroke: "var(--surface-sunken)", strokeWidth: 3, strokeLinejoin: "round" } as const;
const PLOT_W = CHART_WIDTH - PLOT.left - PLOT.right;
const PLOT_H = CHART_HEIGHT - PLOT.top - PLOT.bottom;
const TIME_AXIS_LABEL = "Simulation time (s)";

export const PATIENT_COLOR = "var(--chart-patient)";
export const REFERENCE_COLOR = "var(--chart-reference)";
const FLOW_COLOR = "var(--chart-flow)";
const REFERENCE_DASH = "7 5";

/** Scales `values` into an SVG `points` string within `[padding, width-padding] x [padding, height-padding]`,
 * using the caller-supplied `min`/`max` (shared across a chart's series so they render on one comparable scale).
 *
 * `times` (same length as `values`), when given, places each point by its
 * time rather than its index, so an uneven frame gap does not squeeze a
 * beat into a narrow false peak. */
export function scaleToPoints(
  values: number[],
  width: number,
  height: number,
  padding: number,
  min: number,
  max: number,
  times?: number[]
): string {
  const span = max - min || 1; // guard against a perfectly flat series (e.g. a constant distal pressure)
  const innerWidth = width - padding * 2;
  const innerHeight = height - padding * 2;
  const n = values.length;
  const byTime = times !== undefined && times.length === n && n > 1 && times[n - 1] > times[0];
  const t0 = byTime ? times[0] : 0;
  const tSpan = byTime ? times[n - 1] - times[0] : 1;
  return values
    .map((v, i) => {
      const x = byTime
        ? padding + ((times[i] - t0) / tSpan) * innerWidth
        : padding + (n > 1 ? (i / (n - 1)) * innerWidth : innerWidth / 2);
      const y = padding + innerHeight - ((v - min) / span) * innerHeight;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

// --------------------------------------------------------------------------
// Axes
// --------------------------------------------------------------------------

export interface ChartAxis {
  min: number;
  max: number;
  ticks: number[];
  log: boolean;
  /** True when a linear axis does not start at 0: an axis break is drawn and stated. */
  broken: boolean;
}

function roundTick(v: number): number {
  return Number(v.toFixed(10));
}

/** "Nice" linear tick step (1, 2, 2.5 or 5 x 10^k) giving about `count` intervals over `span`. */
function niceStep(span: number, count: number): number {
  const raw = span / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw * (1 - 1e-9)) ?? 10 * mag;
}

/** Linear axis from 0 to a nice value above `dataMax` -- for magnitudes (pressure drop, velocity, flow). */
export function zeroBasedAxis(dataMax: number, count = 4): ChartAxis {
  const top = dataMax > 0 ? dataMax : 1;
  const step = niceStep(top, count);
  const max = roundTick(Math.ceil((top * 1.0001) / step) * step);
  const ticks: number[] = [];
  for (let v = 0; v <= max + step * 1e-6; v += step) ticks.push(roundTick(v));
  return { min: 0, max, ticks, log: false, broken: false };
}

/** Linear axis fitted to the data (nice bounds around `[dataMin, dataMax]`). When it does not
 * include 0 it is marked `broken`, so the chart draws an axis break and says where it starts. */
export function dataAxis(dataMin: number, dataMax: number, count = 4): ChartAxis {
  const lo = Math.min(dataMin, dataMax);
  const hi = Math.max(dataMin, dataMax);
  const span = hi - lo || Math.abs(hi) * 0.01 || 1;
  const step = niceStep(span, count);
  const min = roundTick(Math.floor(lo / step) * step);
  const max = roundTick(Math.ceil(hi / step) * step === min ? min + step : Math.ceil(hi / step) * step);
  const ticks: number[] = [];
  for (let v = min; v <= max + step * 1e-6; v += step) ticks.push(roundTick(v));
  return { min, max, ticks, log: false, broken: min > 0 || max < 0 };
}

const LOG_STOPS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000];

/** Log axis for the pressure-drop ratio: from 0.8 (or lower if the data go below it -- leaving the
 * healthy band below 1.08 tall enough to label) to the first 1-2-5 stop above both the data and the
 * upper threshold, with headroom. Log, so a ratio of 1.03 and one of 4.85 are both readable. */
export function ratioAxis(dataMin: number, dataMax: number, upperThreshold: number): ChartAxis {
  const min = dataMin < 0.85 ? ([...LOG_STOPS].reverse().find((s) => s <= dataMin * 0.9) ?? 0.1) : 0.8;
  const needed = Math.max(dataMax * 1.2, upperThreshold * 1.2);
  const max = LOG_STOPS.find((s) => s >= needed) ?? needed;
  const ticks = LOG_STOPS.filter((s) => s >= min && s <= max);
  return { min, max, ticks, log: true, broken: false };
}

function yPx(axis: ChartAxis, v: number): number {
  const frac = axis.log
    ? (Math.log10(v) - Math.log10(axis.min)) / (Math.log10(axis.max) - Math.log10(axis.min))
    : (v - axis.min) / (axis.max - axis.min || 1);
  return PLOT.top + PLOT_H * (1 - frac);
}

function xPx(t: number, t0: number, t1: number): number {
  return PLOT.left + (t1 > t0 ? ((t - t0) / (t1 - t0)) * PLOT_W : PLOT_W / 2);
}

function linePoints(values: number[], times: number[], axis: ChartAxis): string {
  const t0 = times[0];
  const t1 = times[times.length - 1];
  return values.map((v, i) => `${xPx(times[i], t0, t1).toFixed(1)},${yPx(axis, v).toFixed(1)}`).join(" ");
}

/** Tick label with as many decimals as the tick spacing needs (at most 3). */
export function formatTick(v: number, ticks: number[]): string {
  if (ticks.length > 1) {
    const step = Math.abs(ticks[1] - ticks[0]);
    let digits = 0;
    while (digits < 3 && Math.abs(step * 10 ** digits - Math.round(step * 10 ** digits)) > 1e-6) digits++;
    return v.toFixed(digits);
  }
  return String(v);
}

/** An axis bound, at up to 4 significant digits (a log axis starts at 0.8, between ticks). */
export function formatBound(v: number): string {
  return String(Number(v.toPrecision(4)));
}

// --------------------------------------------------------------------------
// Chart frame, legend
// --------------------------------------------------------------------------

interface LegendEntry {
  id: string;
  label: string;
  color: string;
  dash?: string;
  width?: number;
  /** Current-value readout, units included. */
  current: string;
  /** One value per plotted time, for the hover tooltip and keyboard stepping. */
  values?: number[];
  /** Decimal places and unit used in the tooltip. */
  digits?: number;
  unit?: string;
}

function LegendSwatch({ color, dash, width }: { color: string; dash?: string; width?: number }) {
  return (
    <svg className="legend-line" width="26" height="8" viewBox="0 0 26 8" aria-hidden="true">
      <line x1="1" y1="4" x2="25" y2="4" style={{ stroke: color }} strokeWidth={width ?? 2} strokeDasharray={dash} />
    </svg>
  );
}

function ChartFigure({
  testId,
  title,
  yLabel,
  axis,
  times,
  legend,
  note,
  children,
}: {
  testId: string;
  title: string;
  /** Y-axis title, units included, e.g. "Pressure drop (mmHg)". */
  yLabel: string;
  axis: ChartAxis;
  times: number[];
  legend: LegendEntry[];
  note?: ReactNode;
  children: ReactNode;
}) {
  // Index of the point under the pointer or the keyboard cursor; null when neither is active.
  const [hover, setHover] = useState<number | null>(null);
  const n = times.length;
  const t0 = times[0];
  const t1 = times[n - 1];
  const timeTicks = t1 > t0 ? [t0, (t0 + t1) / 2, t1] : [t0];
  const bottom = PLOT.top + PLOT_H;
  const tracked = legend.filter((s) => s.values !== undefined && s.values.length === n);

  const nearestIndex = (svgX: number): number => {
    let best = 0;
    let bestDistance = Infinity;
    for (let k = 0; k < n; k += 1) {
      const distance = Math.abs(xPx(times[k], t0, t1) - svgX);
      if (distance < bestDistance) {
        best = k;
        bestDistance = distance;
      }
    }
    return best;
  };

  const handlePointerMove = (event: PointerEvent<SVGRectElement>) => {
    const svg = event.currentTarget.ownerSVGElement;
    if (!svg || n === 0) return;
    const rect = svg.getBoundingClientRect();
    if (rect.width === 0) return;
    setHover(nearestIndex(((event.clientX - rect.left) * CHART_WIDTH) / rect.width));
  };

  const handleKeyDown = (event: KeyboardEvent<SVGSVGElement>) => {
    if (n === 0) return;
    const current = hover ?? n - 1;
    let next: number | null = null;
    if (event.key === "ArrowRight") next = Math.min(n - 1, current + 1);
    else if (event.key === "ArrowLeft") next = Math.max(0, current - 1);
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = n - 1;
    if (next !== null) {
      event.preventDefault();
      setHover(next);
    } else if (event.key === "Escape") {
      setHover(null);
    }
  };

  const i = hover !== null && hover < n ? hover : null;
  const cursorX = i === null ? 0 : xPx(times[i], t0, t1);
  const tooltipLines =
    i === null
      ? []
      : [
          `t = ${times[i].toFixed(2)} s`,
          ...tracked.map((s) => `${s.label}: ${s.values![i].toFixed(s.digits ?? 2)}${s.unit ? ` ${s.unit}` : ""}`),
        ];
  const tooltipWidth = tooltipLines.length === 0 ? 0 : Math.max(...tooltipLines.map((l) => l.length)) * 5.6 + 12;
  const tooltipHeight = tooltipLines.length * 13 + 8;
  const tooltipX = cursorX + 8 + tooltipWidth > PLOT.left + PLOT_W ? cursorX - 8 - tooltipWidth : cursorX + 8;

  return (
    <figure className="chart-figure" data-testid={testId}>
      <figcaption>{title}</figcaption>
      <svg
        viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`}
        role="img"
        tabIndex={0}
        aria-label={`${title}: ${yLabel} against ${TIME_AXIS_LABEL}, axis ${formatBound(axis.min)} to ${formatBound(axis.max)}${axis.log ? ", log scale" : ""}${axis.broken ? ", axis does not start at zero" : ""}. Use the left and right arrow keys to step through points.`}
        onKeyDown={handleKeyDown}
        onFocus={() => setHover((current) => current ?? n - 1)}
        onBlur={() => setHover(null)}
        data-testid={`${testId}-svg`}
      >
        {children}
        {axis.ticks.map((v) => (
          <g key={v}>
            <line x1={PLOT.left} y1={yPx(axis, v)} x2={PLOT.left + PLOT_W} y2={yPx(axis, v)} stroke="currentColor" strokeOpacity={0.12} />
            <text x={PLOT.left - 6} y={yPx(axis, v) + 3.5} fontSize={10} textAnchor="end" fill="currentColor" opacity={0.7}>
              {formatTick(v, axis.ticks)}
            </text>
          </g>
        ))}
        <line x1={PLOT.left} y1={PLOT.top} x2={PLOT.left} y2={bottom} stroke="currentColor" strokeOpacity={0.45} />
        <line x1={PLOT.left} y1={bottom} x2={PLOT.left + PLOT_W} y2={bottom} stroke="currentColor" strokeOpacity={0.45} />
        {axis.broken && (
          <path
            data-testid={`${testId}-axis-break`}
            d={`M ${PLOT.left - 5} ${bottom - 14} l 10 -4 M ${PLOT.left - 5} ${bottom - 9} l 10 -4`}
            stroke="currentColor"
            strokeWidth={1.5}
            fill="none"
          />
        )}
        {timeTicks.map((t, k) => (
          <text
            key={k}
            x={xPx(t, t0, t1)}
            y={bottom + 13}
            fontSize={10}
            textAnchor={k === 0 ? "start" : k === timeTicks.length - 1 ? "end" : "middle"}
            fill="currentColor"
            opacity={0.7}
          >
            {t.toFixed(1)}
          </text>
        ))}
        <text
          data-testid={`${testId}-x-label`}
          x={PLOT.left + PLOT_W / 2}
          y={CHART_HEIGHT - 6}
          fontSize={10.5}
          textAnchor="middle"
          fill="currentColor"
          opacity={0.8}
        >
          {TIME_AXIS_LABEL}
        </text>
        <text
          data-testid={`${testId}-y-label`}
          x={0}
          y={0}
          fontSize={10.5}
          textAnchor="middle"
          fill="currentColor"
          opacity={0.8}
          transform={`translate(13 ${PLOT.top + PLOT_H / 2}) rotate(-90)`}
        >
          {yLabel}
        </text>
        {i !== null && (
          <g data-testid={`${testId}-cursor`} pointerEvents="none">
            <line x1={cursorX} y1={PLOT.top} x2={cursorX} y2={bottom} stroke="currentColor" strokeOpacity={0.55} strokeWidth={1} />
            {tracked.map((s) => (
              <circle key={s.id} cx={cursorX} cy={yPx(axis, s.values![i])} r={3.5} style={{ fill: s.color }} />
            ))}
            <rect
              x={tooltipX}
              y={PLOT.top + 4}
              width={tooltipWidth}
              height={tooltipHeight}
              rx={4}
              style={{ fill: "var(--surface)", stroke: "var(--border-strong)" }}
            />
            {tooltipLines.map((line, k) => (
              <text key={k} x={tooltipX + 6} y={PLOT.top + 4 + 13 + k * 13} fontSize={10} fill="currentColor">
                {line}
              </text>
            ))}
          </g>
        )}
        <rect
          data-testid={`${testId}-hit-area`}
          x={PLOT.left}
          y={PLOT.top}
          width={PLOT_W}
          height={PLOT_H}
          fill="transparent"
          onPointerMove={handlePointerMove}
          onPointerLeave={() => setHover(null)}
        />
      </svg>
      <ul className="chart-legend">
        {legend.map((s) => (
          <li key={s.id} data-testid={`${testId}-legend-${s.id}`}>
            <LegendSwatch color={s.color} dash={s.dash} width={s.width} />
            <span>
              {s.label} ({s.dash ? "dashed line" : "solid line"}):{" "}
              <strong className="chart-readout" data-testid={`${testId}-readout-${s.id}`}>
                {s.current}
              </strong>
            </span>
          </li>
        ))}
      </ul>
      {note && <p className="chart-note">{note}</p>}
    </figure>
  );
}

interface Series {
  id: "patient" | "reference";
  values: number[];
}

const SERIES_STYLE = {
  patient: { label: "Patient", color: PATIENT_COLOR, width: 2.25, dash: undefined },
  reference: { label: "Healthy reference (simulated)", color: REFERENCE_COLOR, width: 1.75, dash: REFERENCE_DASH },
} as const;

/** Patient (solid) vs healthy reference (dashed) on one shared axis. */
function ComparisonLineChart({
  testId,
  title,
  yLabel,
  unit,
  digits,
  times,
  series,
  axis,
  note,
}: {
  testId: string;
  title: string;
  yLabel: string;
  unit: string;
  digits: number;
  times: number[];
  series: Series[];
  axis: ChartAxis;
  note?: ReactNode;
}) {
  const legend: LegendEntry[] = series.map((s) => ({
    id: s.id,
    ...SERIES_STYLE[s.id],
    current: `current ${s.values[s.values.length - 1].toFixed(digits)} ${unit}`,
    values: s.values,
    digits,
    unit,
  }));
  return (
    <ChartFigure testId={testId} title={title} yLabel={yLabel} axis={axis} times={times} legend={legend} note={note}>
      {series.map((s) => (
        <polyline
          key={s.id}
          data-testid={`${testId}-line-${s.id}`}
          fill="none"
          style={{ stroke: SERIES_STYLE[s.id].color }}
          strokeWidth={SERIES_STYLE[s.id].width}
          strokeLinejoin="round"
          strokeLinecap="round"
          strokeDasharray={SERIES_STYLE[s.id].dash}
          points={linePoints(s.values, times, axis)}
        />
      ))}
    </ChartFigure>
  );
}

const BAND_STYLE = [
  { id: "healthy", label: "within healthy range", fill: "var(--ok)" },
  { id: "deviating", label: "deviating", fill: "var(--warn)" },
  { id: "significant", label: "significantly deviating", fill: "var(--danger)" },
] as const;

/** The backend's pressure-drop ratio over time, on a labelled log axis, with the backend's two status
 * thresholds as labelled lines, the three status bands shaded and named, and the reference at 1.0. */
function DeviationChart({
  times,
  ratios,
  summary,
  current = ratios[ratios.length - 1],
  markers = [],
  fullSession = false,
}: {
  times: number[];
  ratios: number[];
  summary: ComparisonSummary;
  /** The latest frame's ratio (the plotted series may be downsampled). */
  current?: number;
  /** Status changes, drawn as labelled vertical lines. */
  markers?: StatusChange[];
  /** True when `times`/`ratios` cover the whole session. */
  fullSession?: boolean;
}) {
  const testId = "deviation-chart";
  const lower = summary.within_healthy_range_max_ratio;
  const upper = summary.deviating_max_ratio;
  const axis = ratioAxis(Math.min(...ratios, current), Math.max(...ratios, current), upper);
  const bounds = [axis.min, lower, upper, axis.max];
  const t0 = times[0];
  const t1 = times[times.length - 1];
  const visibleMarkers = markers.filter((m) => m.t >= t0 && m.t <= t1);
  const legend: LegendEntry[] = [
    {
      id: "patient",
      label: "Patient pressure drop / healthy reference pressure drop",
      color: PATIENT_COLOR,
      width: 2.25,
      current: `current ${current.toFixed(2)}x`,
      values: ratios,
      digits: 2,
      unit: "x",
    },
    {
      id: "reference",
      label: "Healthy reference (simulated), by definition",
      color: REFERENCE_COLOR,
      width: 1.75,
      dash: REFERENCE_DASH,
      current: "1.00x",
      values: ratios.map(() => 1),
      digits: 2,
      unit: "x",
    },
  ];
  const thresholds = [
    { id: "healthy", value: lower, label: `${lower} -- limit of healthy range` },
    { id: "deviating", value: upper, label: `${upper} -- limit of deviating` },
  ];
  return (
    <ChartFigure
      testId={testId}
      title="Deviation from healthy"
      yLabel="Pressure-drop ratio (x, log scale)"
      axis={axis}
      times={times}
      legend={legend}
      note={
        <>
          Log scale, so a ratio near 1 and one several times larger are both readable. Shaded bands are the
          overall-status ranges; the thresholds ({lower} and {upper}) are synthetic and non-clinical.{" "}
          {fullSession
            ? "Whole session shown (downsampled); vertical lines mark each status change."
            : "Without a simulated progression the ratio is constant over a session, so the line is flat."}
        </>
      }
    >
      {BAND_STYLE.map((band, i) => {
        const yTop = yPx(axis, bounds[i + 1]);
        const yBottom = yPx(axis, bounds[i]);
        // The lowest band also holds the reference line at 1.0, so its
        // label sits on the band's bottom edge, below that line.
        const labelY = i === 0 ? yBottom - 4 : yTop + 12;
        return (
          <g key={band.id} data-testid={`${testId}-band-${band.id}`}>
            <rect x={PLOT.left} y={yTop} width={PLOT_W} height={Math.max(0, yBottom - yTop)} style={{ fill: band.fill }} fillOpacity={0.1} />
            <text x={PLOT.left + PLOT_W - 6} y={labelY} fontSize={10} textAnchor="end" fill="currentColor" style={LABEL_HALO}>
              {band.label}
            </text>
          </g>
        );
      })}
      {thresholds.map((th) => (
        <g key={th.id} data-testid={`${testId}-threshold-${th.id}`}>
          <line
            x1={PLOT.left}
            y1={yPx(axis, th.value)}
            x2={PLOT.left + PLOT_W}
            y2={yPx(axis, th.value)}
            stroke="currentColor"
            strokeOpacity={0.6}
            strokeDasharray="2 3"
          />
          <text x={PLOT.left + 6} y={yPx(axis, th.value) - 4} fontSize={10} fill="currentColor" style={LABEL_HALO}>
            {th.label}
          </text>
        </g>
      ))}
      <line
        data-testid={`${testId}-line-reference`}
        x1={PLOT.left}
        y1={yPx(axis, 1)}
        x2={PLOT.left + PLOT_W}
        y2={yPx(axis, 1)}
        style={{ stroke: REFERENCE_COLOR }}
        strokeWidth={1.75}
        strokeDasharray={REFERENCE_DASH}
      />
      <polyline
        data-testid={`${testId}-line-patient`}
        fill="none"
        style={{ stroke: PATIENT_COLOR }}
        strokeWidth={2.25}
        strokeLinejoin="round"
        points={linePoints(ratios, times, axis)}
      />
      {visibleMarkers.map((m) => {
        const x = xPx(m.t, t0, t1);
        return (
          <g key={`${m.t}-${m.to}`} data-testid={`${testId}-status-marker`}>
            <line x1={x} y1={PLOT.top - 4} x2={x} y2={PLOT.top + PLOT_H} stroke="currentColor" strokeWidth={1.25} strokeDasharray="1 2" />
            {/* In the margin above the plot, clear of the band and threshold labels. */}
            <text x={x - 4} y={PLOT.top - 5} fontSize={9.5} textAnchor="end" fill="currentColor" style={LABEL_HALO}>
              {`-> ${m.to} (${m.t.toFixed(0)} s)`}
            </text>
          </g>
        );
      })}
    </ChartFigure>
  );
}

/** Residual narrowing over the whole session: the patient (solid) against the healthy reference (dashed, 0%). */
function NarrowingChart({
  times,
  narrowing,
  current,
  progressive,
}: {
  times: number[];
  narrowing: number[];
  current: number;
  progressive: boolean;
}) {
  const testId = "narrowing-chart";
  const axis = zeroBasedAxis(Math.max(...narrowing, current, 10));
  return (
    <ChartFigure
      testId={testId}
      title="Narrowing over time"
      yLabel="Residual narrowing (%)"
      axis={axis}
      times={times}
      legend={[
        { id: "patient", ...SERIES_STYLE.patient, current: `current ${current.toFixed(1)} %`, values: narrowing, digits: 1, unit: "%" },
        { id: "reference", ...SERIES_STYLE.reference, current: "0.0 % (no narrowing)", values: narrowing.map(() => 0), digits: 1, unit: "%" },
      ]}
      note={
        progressive
          ? `${PROGRESSION_LABEL}: the stent's effectiveness declines on a prescribed schedule, so the narrowing left after the stent grows. Not a biological model; the time scale is arbitrary. Whole session shown (downsampled). Axis starts at 0.`
          : "No simulated progression recorded for this stent, so the narrowing is constant. Axis starts at 0."
      }
    >
      <line
        data-testid={`${testId}-line-reference`}
        x1={PLOT.left}
        y1={yPx(axis, 0)}
        x2={PLOT.left + PLOT_W}
        y2={yPx(axis, 0)}
        style={{ stroke: REFERENCE_COLOR }}
        strokeWidth={1.75}
        strokeDasharray={REFERENCE_DASH}
      />
      <polyline
        data-testid={`${testId}-line-patient`}
        fill="none"
        style={{ stroke: PATIENT_COLOR }}
        strokeWidth={2.25}
        strokeLinejoin="round"
        points={linePoints(narrowing, times, axis)}
      />
    </ChartFigure>
  );
}

/** Flow is the imposed input of this model, identical for patient and reference: one line, never two. */
function FlowChart({ times, flow }: { times: number[]; flow: number[] }) {
  const testId = "flow-chart";
  const axis = zeroBasedAxis(Math.max(...flow));
  const label = "Flow (same for patient and reference: flow is an input to this model)";
  return (
    <ChartFigure
      testId={testId}
      title="Flow"
      yLabel="Flow (mL/s)"
      axis={axis}
      times={times}
      legend={[
        {
          id: "flow",
          label,
          color: FLOW_COLOR,
          width: 2.25,
          current: `patient and reference: current ${flow[flow.length - 1].toFixed(2)} mL/s`,
          values: flow,
          digits: 2,
          unit: "mL/s",
        },
      ]}
      note="Flow proximal = distal for this single-segment model, and the same waveform drives patient and reference, so there is nothing to compare here."
    >
      <polyline
        data-testid={`${testId}-line-flow`}
        fill="none"
        style={{ stroke: FLOW_COLOR }}
        strokeWidth={2.25}
        strokeLinejoin="round"
        points={linePoints(flow, times, axis)}
      />
    </ChartFigure>
  );
}

type UnitCategory = "flow" | "pressure" | "velocity" | "pressure_drop" | "percentage" | "resistance";

type MetricKey = Exclude<keyof SessionMetrics, "session_id" | "scenario_id" | "status" | "units" | "reference">;

interface MetricRow {
  label: string;
  key: MetricKey;
  unitCategory: UnitCategory;
}

interface MetricGroup {
  title: string;
  rows: MetricRow[];
}

/** Every value shown is a real, already-computed field straight from `SessionMetrics` (patient) or its
 * `reference` (healthy reference) -- nothing is derived or recomputed. Only the Difference column is
 * arithmetic on the two (patient minus reference), the same convention as the stream's `comparison`. */
const METRIC_GROUPS: MetricGroup[] = [
  {
    title: "Pressure",
    rows: [
      { label: "Mean pressure", key: "mean_pressure", unitCategory: "pressure" },
      { label: "Min pressure", key: "min_pressure", unitCategory: "pressure" },
      { label: "Max pressure", key: "max_pressure", unitCategory: "pressure" },
      { label: "Mean pressure drop", key: "mean_pressure_drop", unitCategory: "pressure_drop" },
      { label: "Max pressure drop", key: "max_pressure_drop", unitCategory: "pressure_drop" },
      { label: "Mean pressure drop (baseline)", key: "mean_pressure_drop_baseline", unitCategory: "pressure_drop" },
      {
        label: "Mean additional pressure drop (stenosis)",
        key: "mean_pressure_drop_stenosis_extra",
        unitCategory: "pressure_drop",
      },
    ],
  },
  {
    title: "Flow",
    rows: [
      { label: "Mean flow", key: "mean_flow", unitCategory: "flow" },
      { label: "Peak flow", key: "peak_flow", unitCategory: "flow" },
      { label: "Min flow", key: "min_flow", unitCategory: "flow" },
    ],
  },
  {
    title: "Velocity",
    rows: [
      { label: "Mean velocity (baseline segment)", key: "mean_velocity_baseline", unitCategory: "velocity" },
      { label: "Peak velocity (baseline segment)", key: "peak_velocity_baseline", unitCategory: "velocity" },
      { label: "Mean velocity (stenosis segment)", key: "mean_velocity_stenosis", unitCategory: "velocity" },
      { label: "Peak velocity (stenosis segment)", key: "peak_velocity_stenosis", unitCategory: "velocity" },
    ],
  },
  {
    title: "Resistance and narrowing",
    rows: [
      { label: "Total resistance", key: "resistance_total_pa_s_m3", unitCategory: "resistance" },
      { label: "Stenosis percentage", key: "stenosis_percentage", unitCategory: "percentage" },
    ],
  },
];

/** Three decimals, switching to scientific notation for very large magnitudes (resistance, ~1e8 Pa·s/m³). */
function formatValue(value: number): string {
  return Math.abs(value) >= 1e5 ? value.toExponential(3) : value.toFixed(3);
}

/** Values closer than this count as "same" -- display rounding is 3 decimals. */
const SAME_EPSILON = 5e-4;

function formatDifference(patient: number, reference: number, unit: string): { text: string; differs: boolean } {
  const diff = patient - reference;
  if (Math.abs(diff) < SAME_EPSILON) return { text: "same", differs: false };
  const sign = diff > 0 ? "+" : "";
  const pct = reference !== 0 ? ` (${sign}${((diff / Math.abs(reference)) * 100).toFixed(1)}%)` : "";
  return { text: `${sign}${formatValue(diff)} ${unit}${pct}`, differs: true };
}

/** `percentage`/`resistance` aren't in the backend's `units` dict (see
 * `simulation.stentguard_sim.results.UNITS`) -- their unit symbols
 * come directly from the field names/docstrings themselves
 * (`stenosis_percentage`, `resistance_total_pa_s_m3`), not invented. */
function unitLabel(metrics: SessionMetrics, category: UnitCategory): string {
  if (category === "percentage") return "%";
  if (category === "resistance") return "Pa·s/m³";
  return metrics.units[category] ?? "";
}

/** The charts and table MetricsPanel can render, so the dashboard can place each one in its row. */
export type MetricsChartKey = "pressure-drop" | "velocity" | "deviation" | "narrowing" | "pressure" | "flow" | "table";

export interface MetricsPanelProps {
  history: StreamFrame[];
  /** Which charts to render; all of them when omitted. */
  charts?: MetricsChartKey[];
  /** Card heading; "Metrics" when omitted. */
  heading?: string;
  sessionMetrics: SessionMetrics | null;
  metricsError: string | null;
  /** Whole-session trace (deviation and narrowing charts); the other charts use `history`. */
  trace?: SessionTrace;
}

/** Caption for the absolute-pressure chart. The inlet pressure is the fixed outlet pressure plus the
 * pressure drop, so the largest patient-reference difference in absolute pressure is the backend's
 * peak pressure-drop difference. */
function absolutePressureCaption(distal: number, summary: ComparisonSummary | null): string {
  const outlet = `Distal (outlet) pressure is a fixed ${distal.toFixed(1)} mmHg boundary condition for both patient and reference.`;
  if (!summary) return outlet;
  const peak = Math.abs(summary.peak_pressure_drop_difference_mmhg);
  const differ =
    peak < 2
      ? `The absolute pressures differ by less than 2 mmHg (at most ${peak.toFixed(2)} mmHg)`
      : `The absolute pressures differ by at most ${peak.toFixed(2)} mmHg`;
  return `${differ}, which is why the difference charts are shown first. ${outlet}`;
}

export function MetricsPanel({ history, sessionMetrics, metricsError, trace, charts, heading }: MetricsPanelProps) {
  const show = (key: MetricsChartKey) => charts === undefined || charts.includes(key);
  if (history.length === 0) {
    // A chart filtered into a row renders nothing without data; the dashboard shows one empty state.
    if (charts !== undefined) return null;
    return (
      <section aria-label="Simulation metrics" data-testid="metrics-panel" className="card">
        <h2>Metrics</h2>
        <p className="metrics-empty-state" data-testid="metrics-empty">
          No simulation data yet -- charts will appear once a simulation is running.
        </p>
      </section>
    );
  }

  const times = history.map((f) => f.t);
  const latest = history[history.length - 1];
  // Reference/comparison series are drawn only when every frame in the
  // window carries them (always true for a current backend), so the two
  // lines share x positions. Frames from an older backend show the
  // patient line alone and skip the difference charts.
  const hasReference = history.every((f) => f.reference);
  const hasComparison = history.every((f) => f.comparison);
  const hasVelocity = history.every((f) => f.velocity);
  const summary = latest.comparison?.summary ?? null;
  const metricsReference = sessionMetrics?.reference ?? null;

  const withReference = (patient: number[], reference: () => number[]): Series[] =>
    hasReference ? [{ id: "patient", values: patient }, { id: "reference", values: reference() }] : [{ id: "patient", values: patient }];

  const pressure = withReference(
    history.map((f) => f.pressure.proximal),
    () => history.map((f) => f.reference!.pressure.proximal)
  );
  const pressureAxis = dataAxis(
    Math.min(...pressure.flatMap((s) => s.values)),
    Math.max(...pressure.flatMap((s) => s.values))
  );

  return (
    <section aria-label="Simulation metrics" data-testid="metrics-panel" className="card">
      {(charts === undefined || charts.includes("table")) && <h2>{heading ?? "Metrics"}</h2>}
      {charts === undefined && (
        <p className="card-note">
          Charts are ordered by what separates the patient from the healthy reference: pressure drop and velocity at the
          narrowing first, then the deviation ratio, then absolute pressure and flow.
        </p>
      )}

      {show("pressure-drop") && hasComparison &&
        (() => {
          const series: Series[] = [
            { id: "patient", values: history.map((f) => f.comparison!.patient_pressure_drop_mmhg) },
            { id: "reference", values: history.map((f) => f.comparison!.reference_pressure_drop_mmhg) },
          ];
          return (
            <ComparisonLineChart
              testId="pressure-drop-chart"
              title="Pressure drop across the vessel"
              yLabel="Pressure drop (mmHg)"
              unit="mmHg"
              digits={3}
              times={times}
              series={series}
              axis={zeroBasedAxis(Math.max(...series.flatMap((s) => s.values)))}
              note="Inlet minus outlet pressure. Axis starts at 0."
            />
          );
        })()}

      {show("velocity") && hasVelocity &&
        (() => {
          const series = withReference(
            history.map((f) => f.velocity!.stenosis_m_s),
            () => history.map((f) => f.reference!.velocity.stenosis_m_s)
          );
          return (
            <ComparisonLineChart
              testId="velocity-chart"
              title="Velocity at the narrowest section"
              yLabel="Velocity (m/s)"
              unit="m/s"
              digits={3}
              times={times}
              series={series}
              axis={zeroBasedAxis(Math.max(...series.flatMap((s) => s.values)))}
              note="Mean velocity in the stenosis segment; for the healthy reference that segment is not narrowed. The same flow through a narrower lumen moves faster. Axis starts at 0."
            />
          );
        })()}

      {hasComparison &&
        summary &&
        (show("deviation") || show("narrowing")) &&
        (() => {
          const full = trace !== undefined && trace.points.length >= 2;
          const traceTimes = full ? trace.points.map((p) => p.t) : times;
          const progression = latest.comparison!.progression ?? null;
          const currentNarrowing = progression?.residual_stenosis_pct ?? summary.patient_stenosis_pct;
          return (
            <>
              {show("deviation") && <DeviationChart
                times={traceTimes}
                ratios={full ? trace.points.map((p) => p.ratio) : history.map((f) => f.comparison!.pressure_drop_ratio)}
                summary={summary}
                current={latest.comparison!.pressure_drop_ratio}
                markers={trace?.statusChanges ?? []}
                fullSession={full}
              />}
              {show("narrowing") && <NarrowingChart
                times={traceTimes}
                narrowing={
                  full
                    ? trace.points.map((p) => p.narrowingPct)
                    : history.map(
                        (f) => f.comparison!.progression?.residual_stenosis_pct ?? f.comparison!.summary.patient_stenosis_pct
                      )
                }
                current={currentNarrowing}
                progressive={progression !== null}
              />}
            </>
          );
        })()}

      {show("pressure") && <ComparisonLineChart
        testId="pressure-chart"
        title="Absolute pressure (inlet)"
        yLabel="Pressure (mmHg)"
        unit="mmHg"
        digits={2}
        times={times}
        series={pressure}
        axis={pressureAxis}
        note={
          <>
            {absolutePressureCaption(latest.pressure.distal, summary)}
            {pressureAxis.broken && ` The axis starts at ${formatTick(pressureAxis.min, pressureAxis.ticks)} mmHg, not 0 (marked by the break).`}
          </>
        }
      />}

      {show("flow") && <FlowChart times={times} flow={history.map((f) => f.flow.proximal)} />}

      {show("table") && (
      <div className="derived-metrics" data-testid="derived-metrics">
        <h3>Session metrics{metricsReference ? ": patient vs healthy reference" : ""}</h3>
        {metricsError && (
          <p role="alert" className="alert">
            {metricsError}
          </p>
        )}
        {!metricsError && !sessionMetrics && <p className="ml-placeholder">Loading session metrics...</p>}
        {sessionMetrics && (
          <div className="metrics-table-wrap">
            <table className="metrics-table" data-testid="metrics-comparison-table">
              <thead>
                <tr>
                  <th scope="col">Metric</th>
                  <th scope="col" className="num">
                    <span className="legend-dot" style={{ background: PATIENT_COLOR }} aria-hidden="true" />
                    Patient
                  </th>
                  {metricsReference && (
                    <>
                      <th scope="col" className="num">
                        <span className="legend-dot" style={{ background: REFERENCE_COLOR }} aria-hidden="true" />
                        Healthy reference (simulated)
                      </th>
                      <th scope="col" className="num">
                        Difference
                      </th>
                    </>
                  )}
                </tr>
              </thead>
              {METRIC_GROUPS.map((group) => (
                <tbody key={group.title}>
                  <tr className="metrics-group-row">
                    <th scope="rowgroup" colSpan={metricsReference ? 4 : 2}>
                      {group.title}
                    </th>
                  </tr>
                  {group.rows.map((row) => {
                    const unit = unitLabel(sessionMetrics, row.unitCategory);
                    const patientValue = sessionMetrics[row.key];
                    const diff = metricsReference
                      ? formatDifference(patientValue, metricsReference[row.key], unit)
                      : null;
                    return (
                      <tr key={row.key} data-testid={`metric-row-${row.key}`}>
                        <th scope="row">{row.label}</th>
                        <td className="num">
                          {formatValue(patientValue)} {unit}
                        </td>
                        {metricsReference && diff && (
                          <>
                            <td className="num" data-testid={`metric-reference-${row.key}`}>
                              {formatValue(metricsReference[row.key])} {unit}
                            </td>
                            <td
                              className={`num metric-diff${diff.differs ? " differs" : ""}`}
                              data-testid={`metric-diff-${row.key}`}
                            >
                              {diff.text}
                            </td>
                          </>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              ))}
            </table>
          </div>
        )}
        {metricsReference && (
          <p className="chart-note" data-testid="metrics-comparison-note">
            Difference is patient minus healthy reference (percent of the reference value). Flow rate is the imposed
            input of this 0D model, so it is the same for both; the stent result shows up as a larger pressure drop,
            higher resistance and faster flow through the narrowing.
          </p>
        )}
      </div>
      )}
    </section>
  );
}
