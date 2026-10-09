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
 * Velocity: since the monitoring redesign every frame carries the
 * backend-computed `velocity` (and `reference.velocity`), so the
 * stenosis-segment velocity is charted per frame for both; the session
 * summaries (`SessionMetrics.mean_velocity_*`) stay in the table. Nothing
 * is computed from flow/geometry here -- that would be physics outside
 * `simulation/`.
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
 *
 * MONITORING REDESIGN: each chart now compares the patient with the
 * "Healthy reference (simulated)" carried on every frame
 * (`frame.reference`): patient as a solid line, reference as a dashed
 * line in a different colour and a lighter weight, with a legend whose
 * swatch reproduces the line style -- so the two are distinguishable
 * without relying on colour. The distal (outlet) pressure is a fixed
 * boundary condition, identical for patient and reference, so it moves
 * from a chart line to the chart caption; it would otherwise be a third
 * line competing with the reference. Frames from an older backend
 * without `reference` simply show the patient line alone.
 *
 * The session-metrics table compares the patient (`SessionMetrics`) with
 * the healthy reference (`SessionMetrics.reference`) row by row, grouped
 * into pressure, flow, velocity and resistance, with a Difference column
 * (patient minus reference). Without a `reference` it shows the patient
 * column alone.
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
  width?: number;
}

export const PATIENT_COLOR = "#c2410c";
export const REFERENCE_COLOR = "#2563eb";
const REFERENCE_DASH = "7 5";

/** Scales `values` into an SVG `points` string within `[padding, width-padding] x [padding, height-padding]`,
 * using the caller-supplied `min`/`max` (shared across a chart's series so they render on one comparable scale).
 *
 * `times` (same length as `values`), when given, places each point by its
 * time rather than its index. Frames do not arrive at a perfectly steady
 * rate -- the backend skips ahead after a slow tick, e.g. while the first
 * ML prediction is computed -- so index spacing would squeeze the beat
 * that contains a gap into a narrow false peak. */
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

function LineChart({
  testId,
  title,
  unit,
  series,
  times,
  note,
}: {
  testId: string;
  title: string;
  unit: string;
  series: ChartSeries[];
  /** Frame times shared by every series, for time-based x positions. */
  times: number[];
  note?: string;
}) {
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
            strokeWidth={s.width ?? 2}
            strokeLinejoin="round"
            strokeLinecap="round"
            strokeDasharray={s.dash}
            points={scaleToPoints(s.values, CHART_WIDTH, CHART_HEIGHT, CHART_PADDING, min, max, times)}
          />
        ))}
      </svg>
      <ul className="chart-legend">
        {series.map((s) => (
          <li key={s.id} data-testid={`${testId}-legend-${s.id}`}>
            <svg className="legend-line" width="26" height="8" viewBox="0 0 26 8" aria-hidden="true">
              <line x1="1" y1="4" x2="25" y2="4" stroke={s.color} strokeWidth={s.width ?? 2} strokeDasharray={s.dash} />
            </svg>
            {s.label} ({s.dash ? "dashed line" : "solid line"}): latest {s.values[s.values.length - 1].toFixed(2)}{" "}
            {unit}
          </li>
        ))}
      </ul>
      {note && <p className="chart-note">{note}</p>}
    </figure>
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

  const times = history.map((f) => f.t);
  const pressurePatient = history.map((f) => f.pressure.proximal);
  const flowPatient = history.map((f) => f.flow.proximal);
  // The reference series is only drawn when every frame in the window
  // carries one (always true for a current backend), so the two lines
  // always share the same x positions.
  const hasReference = history.every((f) => f.reference);
  const pressureReference = hasReference ? history.map((f) => f.reference!.pressure.proximal) : [];
  const flowReference = hasReference ? history.map((f) => f.reference!.flow.proximal) : [];
  const distal = history[history.length - 1].pressure.distal;
  // Velocity through the narrowing: backend-computed per frame (patient
  // `velocity`, reference `reference.velocity`), never derived here.
  const hasVelocity = history.every((f) => f.velocity);
  const velocityPatient = hasVelocity ? history.map((f) => f.velocity!.stenosis_m_s) : [];
  const velocityReference = hasVelocity && hasReference ? history.map((f) => f.reference!.velocity.stenosis_m_s) : [];
  const metricsReference = sessionMetrics?.reference ?? null;

  const referenceSeries = (values: number[]): ChartSeries[] =>
    hasReference
      ? [
          {
            id: "reference",
            label: "Healthy reference (simulated)",
            values,
            color: REFERENCE_COLOR,
            dash: REFERENCE_DASH,
            width: 1.75,
          },
        ]
      : [];

  return (
    <section aria-label="Simulation metrics" data-testid="metrics-panel" className="card">
      <h2>Metrics</h2>

      <LineChart
        testId="pressure-chart"
        title="Pressure"
        times={times}
        unit="mmHg"
        series={[
          { id: "patient", label: "Patient", values: pressurePatient, color: PATIENT_COLOR, width: 2.25 },
          ...referenceSeries(pressureReference),
        ]}
        note={`Distal (outlet) pressure is a fixed ${distal.toFixed(1)} mmHg boundary condition for both patient and reference.`}
      />

      <LineChart
        testId="flow-chart"
        title="Flow"
        times={times}
        unit="mL/s"
        series={[
          { id: "patient", label: "Patient", values: flowPatient, color: PATIENT_COLOR, width: 2.25 },
          ...referenceSeries(flowReference),
        ]}
        note="Flow proximal = distal for this single-segment model. Flow is the imposed input, so patient and reference flow coincide."
      />

      {hasVelocity && (
        <LineChart
          testId="velocity-chart"
          title="Velocity through the narrowing"
          times={times}
          unit="m/s"
          series={[
            { id: "patient", label: "Patient", values: velocityPatient, color: PATIENT_COLOR, width: 2.25 },
            ...referenceSeries(velocityReference),
          ]}
          note="Mean velocity in the stenosis segment. The same flow through a narrower lumen moves faster, so this is where a residual narrowing shows on the flow side."
        />
      )}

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
    </section>
  );
}
