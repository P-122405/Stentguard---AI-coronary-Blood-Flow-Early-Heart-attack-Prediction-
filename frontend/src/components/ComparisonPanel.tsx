/**
 * Monitoring redesign / comparison view: patient vs. "Healthy reference
 * (simulated)". Displays the backend-computed `StreamFrame.comparison`
 * block (and its per-session `summary`) as-is -- nothing here is
 * recomputed; the only work is formatting.
 *
 * The overall status is shown once, by the monitoring header badge, and
 * the ML class once, by the ML Assessment card. This panel shows only
 * what the charts do not:
 *  1. The differences and ratios: narrowing after the stent, lumen area
 *     (mm² and % of healthy), peak pressure drop and peak velocity as
 *     differences, and resistance as a ratio. Raw values that a chart
 *     already reads out live are left to the chart.
 *  2. The trend and simulated progression, when the backend sends them.
 *  3. A neutral note when the physics status and the ML class disagree,
 *     linking to the known limitation. Both results stay visible in
 *     the header and the ML card.
 *  4. The absolute pressure and flow differences per frame.
 *
 * The thresholds are synthetic and non-clinical
 * (backend/app/services/comparison.py).
 */
import type { ComparisonFrame, ComparisonStatus, ComparisonSummary, ProgressionFrame, TrendFrame } from "../api/types";

export const STATUS_TONE: Record<ComparisonStatus, string> = {
  "within healthy range": "ok",
  deviating: "warn",
  "significantly deviating": "danger",
};

/**
 * Status as a shape, so it does not rely on colour alone: a check for within
 * healthy range, a triangle for deviating, an octagon for significantly
 * deviating. Drawn in the current text colour, so it follows the badge tone.
 */
export function StatusIcon({ status }: { status: ComparisonStatus }) {
  const shape = status === "within healthy range" ? "check" : status === "deviating" ? "triangle" : "octagon";
  const common = { width: 14, height: 14, viewBox: "0 0 24 24", "aria-hidden": true as const, className: "status-icon", "data-shape": shape };
  if (status === "within healthy range") {
    return (
      <svg {...common}>
        <circle cx="12" cy="12" r="10" fill="currentColor" />
        <path d="M7 12.5l3.2 3.2L17 9" stroke="var(--on-accent)" strokeWidth={2.4} fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  }
  if (status === "deviating") {
    return (
      <svg {...common}>
        <path d="M12 2.5 22.5 21h-21z" fill="currentColor" />
        <path d="M12 9v5.5" stroke="var(--on-accent)" strokeWidth={2.2} strokeLinecap="round" />
        <circle cx="12" cy="17.6" r="1.3" fill="var(--on-accent)" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <path d="M8 2h8l6 6v8l-6 6H8l-6-6V8z" fill="currentColor" />
      <path d="M12 7v6" stroke="var(--on-accent)" strokeWidth={2.4} strokeLinecap="round" />
      <circle cx="12" cy="16.8" r="1.4" fill="var(--on-accent)" />
    </svg>
  );
}

const ML_LEVEL: Record<string, number> = { healthy: 0, mild: 1, moderate: 2, severe: 2 };
const STATUS_LEVEL: Record<ComparisonStatus, number> = {
  "within healthy range": 0,
  deviating: 1,
  "significantly deviating": 2,
};

export const LIMITATION_ANCHOR_ID = "limitation-class-boundary";

/** `t` seconds -> "MM:SS" (or "H:MM:SS" past an hour). */
export function formatElapsed(t: number): string {
  const total = Math.max(0, Math.floor(t));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  const mmss = `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
  return hours > 0 ? `${hours}:${mmss}` : mmss;
}

function signed(value: number, digits: number): string {
  const text = value.toFixed(digits);
  return value > 0 ? `+${text}` : text;
}

const TREND_SYMBOL: Record<TrendFrame["direction"], string> = { rising: "↑", stable: "→", falling: "↓" };

/** "rising, +0.0123 per s over the last 10 s" -- the backend's trend, in words. */
export function trendText(trend: TrendFrame): string {
  const rate = `${trend.rate_per_s > 0 ? "+" : ""}${trend.rate_per_s.toFixed(4)} per s`;
  const window = `over the last ${trend.window_s.toFixed(0)} s`;
  return trend.direction === "stable" ? `stable (${rate} ${window})` : `${trend.direction}, ${rate} ${window}`;
}

/** "3.25 in about 42 s (linear estimate)", or null when the backend sends none. */
export function nextThresholdText(trend: TrendFrame): string | null {
  if (trend.seconds_to_next_threshold === null || trend.next_threshold === null) return null;
  return `${trend.next_threshold} in about ${Math.max(0, trend.seconds_to_next_threshold).toFixed(0)} s (linear estimate)`;
}

function progressionText(progression: ProgressionFrame): string {
  const state = progression.active
    ? `${(progression.fraction_complete * 100).toFixed(0)}% of the way to ${progression.final_effectiveness.toFixed(2)}`
    : `final value reached, holding`;
  return `stent effectiveness ${progression.effectiveness.toFixed(3)}, narrowing ${progression.residual_stenosis_pct.toFixed(1)}% -- ${state}`;
}

/** Which class boundary a physics/ML disagreement sits at, for the neutral note. */
function disagreementBoundary(status: ComparisonStatus, mlClass: string | null): string {
  const levels = [STATUS_LEVEL[status], mlClass !== null ? (ML_LEVEL[mlClass] ?? -1) : -1].sort();
  if (levels[0] === 0 && levels[1] === 1) return "near the healthy/mild boundary";
  if (levels[0] === 1 && levels[1] === 2) return "near the mild/moderate boundary";
  return "when a value lies close to a class boundary";
}

interface Row {
  key: string;
  label: string;
  /** Extra raw values, only where no chart shows them. */
  detail?: string;
  /** `null` when the quantity has no difference to show. */
  difference: string | null;
  /** `null` when the quantity has no ratio to show. */
  ratio: string | null;
}

/** Only differences and ratios, plus lumen area, which no chart reads out. The pressure drop and velocity charts show both patient and reference live. */
function summaryRows(s: ComparisonSummary): Row[] {
  return [
    {
      key: "narrowing",
      label: "Narrowing after stent",
      difference: `${signed(s.stenosis_difference_pct_points, 1)} percentage points`,
      ratio: null,
    },
    {
      key: "lumen-area",
      label: "Lumen area at the narrowest section",
      detail: `patient ${s.patient_lumen_area_mm2.toFixed(2)} mm², healthy reference ${s.reference_lumen_area_mm2.toFixed(2)} mm²`,
      difference: `${signed(s.lumen_area_difference_mm2, 2)} mm²`,
      ratio: `${s.lumen_area_pct_of_reference.toFixed(1)}% of healthy`,
    },
    {
      key: "pressure-drop",
      label: "Peak pressure drop",
      difference: `${signed(s.peak_pressure_drop_difference_mmhg, 3)} mmHg`,
      ratio: `${s.peak_pressure_drop_ratio.toFixed(2)}x`,
    },
    {
      key: "velocity",
      label: "Peak velocity at the narrowing",
      difference: `${signed(s.peak_stenosis_velocity_difference_m_s, 3)} m/s`,
      ratio: `${s.peak_stenosis_velocity_ratio.toFixed(2)}x`,
    },
    {
      key: "resistance",
      label: "Resistance",
      difference: null,
      ratio: `${s.resistance_ratio.toFixed(2)}x`,
    },
  ];
}

export interface ComparisonPanelProps {
  comparison: ComparisonFrame | null;
  /** True while a session is starting/running/paused. */
  active: boolean;
}

export function ComparisonPanel({ comparison, active }: ComparisonPanelProps) {
  return (
    <section aria-label="Comparison with healthy reference" className="card" data-testid="comparison-panel">
      <div className="card-header">
        <h2>Comparison with healthy reference</h2>
      </div>

      {!comparison && (
        <p className="ml-placeholder" data-testid="comparison-empty">
          {active
            ? "Waiting for the first frame..."
            : "Select a patient and start monitoring to compare them with the healthy reference (simulated)."}
        </p>
      )}

      {comparison && (
        <>
          {(comparison.trend || comparison.progression) && (
            <dl className="comparison-live">
              {comparison.trend && (
                <div className="comparison-live-row" data-testid="comparison-trend" data-direction={comparison.trend.direction}>
                  <dt>Trend</dt>
                  <dd>
                    <span aria-hidden="true">{TREND_SYMBOL[comparison.trend.direction]} </span>
                    {trendText(comparison.trend)}
                    {nextThresholdText(comparison.trend) && (
                      <span data-testid="comparison-trend-estimate">
                        {"; next threshold "}
                        {nextThresholdText(comparison.trend)}
                      </span>
                    )}
                  </dd>
                </div>
              )}
              {comparison.progression && (
                <div className="comparison-live-row" data-testid="comparison-progression">
                  <dt>{comparison.progression.label}</dt>
                  <dd>{progressionText(comparison.progression)}</dd>
                </div>
              )}
            </dl>
          )}

          <div className="metrics-table-wrap">
            <table className="metrics-table comparison-table" data-testid="comparison-table">
              <thead>
                <tr>
                  <th scope="col">What differs</th>
                  <th scope="col" className="num">
                    Difference
                  </th>
                  <th scope="col" className="num">
                    Ratio
                  </th>
                </tr>
              </thead>
              <tbody>
                {summaryRows(comparison.summary).map((row) => (
                  <tr key={row.key} data-testid={`comparison-row-${row.key}`}>
                    <th scope="row">
                      {row.label}
                      {row.detail && <span className="comparison-row-detail">{row.detail}</span>}
                    </th>
                    <td className="num metric-diff differs">{row.difference ?? "--"}</td>
                    <td className="num">{row.ratio ?? "--"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {comparison.ml_agrees_with_status === false && (
            <p className="method-disagreement" role="note" data-testid="method-disagreement">
              The two methods disagree: the physics comparison says <strong>{comparison.status}</strong>, the ML
              classifier says <strong>{comparison.ml_flow_state}</strong>. This happens{" "}
              {disagreementBoundary(comparison.status, comparison.ml_flow_state)}, where the threshold and the classifier
              can fall on different sides. Both results are shown.{" "}
              <a href={`#${LIMITATION_ANCHOR_ID}`}>See the known limitation.</a>
            </p>
          )}

          <details className="limitation-note" id={LIMITATION_ANCHOR_ID} data-testid="limitation-note">
            <summary>Known limitation: the two methods near a class boundary</summary>
            <p>
              The physics status uses the patient/reference pressure-drop ratio with thresholds placed at the default
              vessel&apos;s 10% and 50% narrowing. The ML classifier was trained on synthetic runs labelled at the same
              boundaries, and misclassifies some runs just either side of them. For example, a 12% residual narrowing
              (ratio 1.10, just above 1.08) is &quot;deviating&quot; on physics but is predicted &quot;healthy&quot;
              at about 68% confidence. Neither is a diagnosis. Source: docs/limitations.md, &quot;Stented-preset
              boundary case&quot;.
            </p>
          </details>

          <h3 className="comparison-subhead">Right now</h3>
          <dl className="comparison-grid">
            <div className="comparison-item">
              <dt>Absolute pressure difference</dt>
              <dd data-testid="comparison-pressure-diff">
                {signed(comparison.pressure_difference_mmhg, 2)} mmHg ({signed(comparison.pressure_difference_pct, 2)}%)
              </dd>
            </div>
            <div className="comparison-item">
              <dt>Flow difference</dt>
              <dd data-testid="comparison-flow-diff">
                {signed(comparison.flow_difference_ml_s, 2)} mL/s ({signed(comparison.flow_difference_pct, 2)}%)
              </dd>
            </div>
          </dl>

          <p className="card-note">
            Physics status thresholds on the pressure-drop ratio: within healthy range up to {comparison.summary.within_healthy_range_max_ratio}x,
            deviating up to {comparison.summary.deviating_max_ratio}x. These are synthetic, non-clinical thresholds, not a
            diagnosis. Flow is the imposed input of this 0D model, so patient and reference flow are identical and the
            flow difference is always zero.
          </p>
        </>
      )}
    </section>
  );
}
