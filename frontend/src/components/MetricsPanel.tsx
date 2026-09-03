/**
 * Phase 6 Step 6: metrics/time-series visualization (Section 28:
 * "Flow/pressure over time -- live-appending line charts, proximal
 * vs. distal traces"; Section 42 MVP: "pressure, flow rate, velocity;
 * basic derived metrics"). Purely presentational -- receives the
 * accumulated real `StreamFrame` history and the real
 * `GET /metrics/{session_id}` response as props; has no API,
 * WebSocket, or `useSimulation()` knowledge of its own (mirrors
 * `VesselCanvas`'s Step 5 boundary exactly).
 *
 * Chart implementation: inline SVG, not a chart library. No chart
 * library is in `package.json` (Section 33/34 name Recharts as
 * aspirational, not yet installed -- the same gap Steps 4-5 already
 * documented for Zustand/Recharts respectively), and adding one here
 * would be exactly the "material architecture decision" the Step 6
 * brief says to stop before making. SVG scales responsively via
 * `viewBox` with no `ResizeObserver`/canvas sizing code at all --
 * genuinely the smallest implementation, not merely the cheapest.
 *
 * Velocity gap (see this file's own `buildMetricRows`): `StreamFrame`
 * carries no per-frame velocity at all (only `pressure`/`flow`) --
 * confirmed by direct inspection of `backend/app/schemas/simulation
 * .py`. Velocity exists only as session-summary scalars
 * (`SessionMetrics.mean_velocity_baseline` etc.), which is exactly
 * what `GET /metrics/{session_id}` is for. Computing a per-frame
 * velocity in the frontend (e.g. from flow/geometry) would be a new
 * physics calculation this project's own rules forbid doing outside
 * `simulation/`, so velocity is shown here as the real backend-
 * computed summary values, not a fabricated time series. Documented
 * as a load-bearing decision, not silently substituted.
 *
 * Flow proximal/distal: `FlowReading.distal` is documented as always
 * exactly equal to `proximal` for this single, non-branching lumped
 * segment -- plotting two identical overlapping lines would be
 * genuinely misleading (implying two independently-measured values),
 * so flow is shown as one series with an explicit caption stating the
 * equality, rather than either fabricating a difference or silently
 * dropping the fact that `distal` exists. Pressure's proximal/distal
 * values are NOT equal (distal is a fixed reference, proximal varies)
 * so both are plotted, distinguished by both color and dash pattern.
 */
import type { SessionMetrics, StreamFrame } from "../api/types";

const CHART_WIDTH = 600;
const CHART_HEIGHT = 160;
const CHART_PADDING = 28;

interface ChartSeries {
  id: string;
  label: string;
  values: number[];
  color: string;
  dash?: string;
}

/** Scales `values` into an SVG `points` string within `[padding, width-padding] x [padding, height-padding]`,
 * using the caller-supplied `min`/`max` (shared across a chart's series so they render on one comparable scale). */
export function scaleToPoints(
  values: number[],
  width: number,
  height: number,
  padding: number,
  min: number,
  max: number
): string {
  const span = max - min || 1; // guard against a perfectly flat series (e.g. a constant distal pressure)
  const innerWidth = width - padding * 2;
  const innerHeight = height - padding * 2;
  const n = values.length;
  return values
    .map((v, i) => {
      const x = padding + (n > 1 ? (i / (n - 1)) * innerWidth : innerWidth / 2);
      const y = padding + innerHeight - ((v - min) / span) * innerHeight;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

function LineChart({ testId, title, unit, series }: { testId: string; title: string; unit: string; series: ChartSeries[] }) {
  const allValues = series.flatMap((s) => s.values);
  const min = Math.min(...allValues);
  const max = Math.max(...allValues);
  const midY = CHART_PADDING + (CHART_HEIGHT - CHART_PADDING * 2) / 2;

  return (
    <figure className="chart-figure" data-testid={testId}>
      <figcaption>
        {title} ({unit})
      </figcaption>
      <svg
        viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`}
        role="img"
        aria-label={`${title} over time, in ${unit}, ranging from ${min.toFixed(1)} to ${max.toFixed(1)}`}
      >
        <line
          x1={CHART_PADDING}
          y1={CHART_PADDING}
          x2={CHART_WIDTH - CHART_PADDING}
          y2={CHART_PADDING}
          stroke="currentColor"
          strokeOpacity={0.12}
        />
        <line
          x1={CHART_PADDING}
          y1={midY}
          x2={CHART_WIDTH - CHART_PADDING}
          y2={midY}
          stroke="currentColor"
          strokeOpacity={0.12}
        />
        <line
          x1={CHART_PADDING}
          y1={CHART_HEIGHT - CHART_PADDING}
          x2={CHART_WIDTH - CHART_PADDING}
          y2={CHART_HEIGHT - CHART_PADDING}
          stroke="currentColor"
          strokeOpacity={0.12}
        />
        <text x={CHART_PADDING} y={14} fontSize={10} fill="currentColor" opacity={0.55}>
          {max.toFixed(1)}
        </text>
        <text x={CHART_PADDING} y={CHART_HEIGHT - 8} fontSize={10} fill="currentColor" opacity={0.55}>
          {min.toFixed(1)}
        </text>
        {series.map((s) => (
          <polyline
            key={s.id}
            data-testid={`${testId}-line-${s.id}`}
            fill="none"
            stroke={s.color}
            strokeWidth={2}
            strokeLinejoin="round"
            strokeLinecap="round"
            strokeDasharray={s.dash}
            points={scaleToPoints(s.values, CHART_WIDTH, CHART_HEIGHT, CHART_PADDING, min, max)}
          />
        ))}
      </svg>
      <ul className="chart-legend">
        {series.map((s) => (
          <li key={s.id}>
            <span className="legend-swatch" style={{ background: s.color }} />
            {s.label} ({s.dash ? "dashed line" : "solid line"}): latest {s.values[s.values.length - 1].toFixed(2)}{" "}
            {unit}
          </li>
        ))}
      </ul>
    </figure>
  );
}

type UnitCategory = "flow" | "pressure" | "velocity" | "pressure_drop" | "percentage" | "resistance";

interface MetricRow {
  label: string;
  value: number;
  unitCategory: UnitCategory;
}

/** Every row here is a real, already-computed field straight from `SessionMetrics` -- nothing is derived or recomputed. */
function buildMetricRows(metrics: SessionMetrics): MetricRow[] {
  return [
    { label: "Mean flow", value: metrics.mean_flow, unitCategory: "flow" },
    { label: "Peak flow", value: metrics.peak_flow, unitCategory: "flow" },
    { label: "Min flow", value: metrics.min_flow, unitCategory: "flow" },
    { label: "Mean pressure", value: metrics.mean_pressure, unitCategory: "pressure" },
    { label: "Min pressure", value: metrics.min_pressure, unitCategory: "pressure" },
    { label: "Max pressure", value: metrics.max_pressure, unitCategory: "pressure" },
    { label: "Mean velocity (baseline segment)", value: metrics.mean_velocity_baseline, unitCategory: "velocity" },
    { label: "Peak velocity (baseline segment)", value: metrics.peak_velocity_baseline, unitCategory: "velocity" },
    { label: "Mean velocity (stenosis segment)", value: metrics.mean_velocity_stenosis, unitCategory: "velocity" },
    { label: "Peak velocity (stenosis segment)", value: metrics.peak_velocity_stenosis, unitCategory: "velocity" },
    { label: "Mean pressure drop", value: metrics.mean_pressure_drop, unitCategory: "pressure_drop" },
    { label: "Max pressure drop", value: metrics.max_pressure_drop, unitCategory: "pressure_drop" },
    { label: "Mean pressure drop (baseline)", value: metrics.mean_pressure_drop_baseline, unitCategory: "pressure_drop" },
    {
      label: "Mean additional pressure drop (stenosis)",
      value: metrics.mean_pressure_drop_stenosis_extra,
      unitCategory: "pressure_drop",
    },
    { label: "Stenosis percentage", value: metrics.stenosis_percentage, unitCategory: "percentage" },
    { label: "Total resistance", value: metrics.resistance_total_pa_s_m3, unitCategory: "resistance" },
  ];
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

export interface MetricsPanelProps {
  history: StreamFrame[];
  sessionMetrics: SessionMetrics | null;
  metricsError: string | null;
}

export function MetricsPanel({ history, sessionMetrics, metricsError }: MetricsPanelProps) {
  if (history.length === 0) {
    return (
      <section aria-label="Simulation metrics" data-testid="metrics-panel" className="card">
        <h2>Metrics</h2>
        <p className="metrics-empty-state" data-testid="metrics-empty">
          No simulation data yet -- charts will appear once a simulation is running.
        </p>
      </section>
    );
  }

  const pressureProximal = history.map((f) => f.pressure.proximal);
  const pressureDistal = history.map((f) => f.pressure.distal);
  const flowProximal = history.map((f) => f.flow.proximal);

  return (
    <section aria-label="Simulation metrics" data-testid="metrics-panel" className="card">
      <h2>Metrics</h2>

      <LineChart
        testId="pressure-chart"
        title="Pressure"
        unit="mmHg"
        series={[
          { id: "proximal", label: "Proximal pressure", values: pressureProximal, color: "#c2410c" },
          {
            id: "distal",
            label: "Distal pressure (fixed reference)",
            values: pressureDistal,
            color: "#2563eb",
            dash: "6 4",
          },
        ]}
      />

      <LineChart
        testId="flow-chart"
        title="Flow"
        unit="mL/s"
        series={[
          {
            id: "flow",
            label: "Flow (proximal = distal for this single-segment model)",
            values: flowProximal,
            color: "#16a34a",
          },
        ]}
      />

      <div data-testid="derived-metrics">
        <h3>Session-level derived metrics</h3>
        {metricsError && (
          <p role="alert" className="alert">
            {metricsError}
          </p>
        )}
        {!metricsError && !sessionMetrics && <p className="ml-placeholder">Loading session metrics...</p>}
        {sessionMetrics && (
          <dl className="derived-metrics-grid">
            {buildMetricRows(sessionMetrics).map((row) => (
              <div className="derived-metric" key={row.label}>
                <dt>{row.label}</dt>
                <dd>
                  {row.value.toFixed(3)} {unitLabel(sessionMetrics, row.unitCategory)}
                </dd>
              </div>
            ))}
          </dl>
        )}
      </div>
    </section>
  );
}
