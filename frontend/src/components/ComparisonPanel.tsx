/**
 * Monitoring redesign / comparison view: patient vs. "Healthy reference
 * (simulated)". Displays the backend-computed `StreamFrame.comparison`
 * block (and its per-session `summary`) as-is -- nothing here is
 * recomputed; the only work is formatting and choosing which sentence
 * to show.
 *
 * Layout, most informative first:
 *  1. The overall (physics) status as a large badge -- icon, label and
 *     a plain-language sentence, never colour alone.
 *  2. The numbers that actually differ, each as patient / reference /
 *     difference: narrowing after the stent, lumen area, peak pressure
 *     drop, peak velocity at the narrowing, resistance.
 *  3. Two separate results -- "Physics comparison" (the threshold
 *     status) and "ML classifier" (class and confidence) -- with a
 *     neutral note when the backend reports that they disagree, linking
 *     to the known limitation. Neither result is ever hidden.
 *  4. The live per-frame values (pressure drop now, ratio, absolute
 *     pressure and flow differences).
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

const STATUS_LEVEL: Record<ComparisonStatus, number> = {
  "within healthy range": 0,
  deviating: 1,
  "significantly deviating": 2,
};

const ML_LEVEL: Record<string, number> = { healthy: 0, mild: 1, moderate: 2, severe: 2 };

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

function sci(value: number): string {
  return value.toExponential(3);
}

/** The plain-language sentence under the status badge, from the backend's ratio. */
export function statusSentence(ratio: number): string {
  if (Math.abs(ratio - 1) < 0.005) return "Pressure drop is the same as the healthy reference.";
  return `Pressure drop is ${ratio.toFixed(2)} times the healthy reference.`;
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
  patient: string;
  reference: string;
  difference: string;
}

function summaryRows(s: ComparisonSummary): Row[] {
  return [
    {
      key: "narrowing",
      label: "Narrowing after stent",
      patient: `${s.patient_stenosis_pct.toFixed(1)} %`,
      reference: `${s.reference_stenosis_pct.toFixed(1)} %`,
      difference: `${signed(s.stenosis_difference_pct_points, 1)} percentage points`,
    },
    {
      key: "lumen-area",
      label: "Lumen area at the narrowest section",
      patient: `${s.patient_lumen_area_mm2.toFixed(2)} mm²`,
      reference: `${s.reference_lumen_area_mm2.toFixed(2)} mm²`,
      difference: `${signed(s.lumen_area_difference_mm2, 2)} mm² (${s.lumen_area_pct_of_reference.toFixed(1)}% of healthy)`,
    },
    {
      key: "pressure-drop",
      label: "Peak pressure drop",
      patient: `${s.patient_peak_pressure_drop_mmhg.toFixed(3)} mmHg`,
      reference: `${s.reference_peak_pressure_drop_mmhg.toFixed(3)} mmHg`,
      difference: `${signed(s.peak_pressure_drop_difference_mmhg, 3)} mmHg (${s.peak_pressure_drop_ratio.toFixed(2)}x)`,
    },
    {
      key: "velocity",
      label: "Peak velocity at the narrowing",
      patient: `${s.patient_peak_stenosis_velocity_m_s.toFixed(3)} m/s`,
      reference: `${s.reference_peak_stenosis_velocity_m_s.toFixed(3)} m/s`,
      difference: `${signed(s.peak_stenosis_velocity_difference_m_s, 3)} m/s (${s.peak_stenosis_velocity_ratio.toFixed(2)}x)`,
    },
    {
      key: "resistance",
      label: "Resistance",
      patient: `${sci(s.patient_resistance_pa_s_m3)} Pa·s/m³`,
      reference: `${sci(s.reference_resistance_pa_s_m3)} Pa·s/m³`,
      difference: `${s.resistance_ratio.toFixed(2)}x`,
    },
  ];
}

export interface ComparisonPanelProps {
  comparison: ComparisonFrame | null;
  /** The latest frame's `t`, or `null` before the first frame. */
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
          <div
            className="comparison-badge"
            data-tone={STATUS_TONE[comparison.status]}
            data-testid="comparison-status"
            role="status"
          >
            <span className="comparison-badge-icon" aria-hidden="true">
              <StatusIcon status={comparison.status} />
            </span>
            <span className="comparison-badge-text">
              <span className="comparison-badge-kicker">Overall status (physics comparison)</span>
              <strong className="comparison-badge-label">{comparison.status}</strong>
            </span>
          </div>
          <p className="comparison-sentence" data-testid="comparison-sentence">
            {statusSentence(comparison.pressure_drop_ratio)}
          </p>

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
                    Patient
                  </th>
                  <th scope="col" className="num">
                    Healthy reference
                  </th>
                  <th scope="col" className="num">
                    Difference
                  </th>
                </tr>
              </thead>
              <tbody>
                {summaryRows(comparison.summary).map((row) => (
                  <tr key={row.key} data-testid={`comparison-row-${row.key}`}>
                    <th scope="row">{row.label}</th>
                    <td className="num">{row.patient}</td>
                    <td className="num">{row.reference}</td>
                    <td className="num metric-diff differs">{row.difference}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="method-results">
            <div className="method-result" data-testid="physics-result">
              <h3>Physics comparison</h3>
              <p className="method-result-value">
                <span aria-hidden="true">
                  <StatusIcon status={comparison.status} />{" "}
                </span>
                {comparison.status}
              </p>
              <p className="method-result-detail">
                Pressure-drop ratio{" "}
                <span data-testid="comparison-ratio">{comparison.pressure_drop_ratio.toFixed(2)}x</span> against
                thresholds {comparison.summary.within_healthy_range_max_ratio} and{" "}
                {comparison.summary.deviating_max_ratio}.
              </p>
            </div>
            <div className="method-result" data-testid="ml-result">
              <h3>ML classifier</h3>
              <p className="method-result-value" data-testid="comparison-ml">
                {comparison.ml_flow_state === null
                  ? "warming up"
                  : `${comparison.ml_flow_state} (confidence ${(comparison.ml_confidence ?? 0).toFixed(2)})`}
              </p>
              <p className="method-result-detail">Random forest trained on synthetic simulations of the patient.</p>
            </div>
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
              <dt>Pressure drop, patient / reference</dt>
              <dd data-testid="comparison-pressure-drops">
                {comparison.patient_pressure_drop_mmhg.toFixed(3)} / {comparison.reference_pressure_drop_mmhg.toFixed(3)}{" "}
                mmHg
              </dd>
            </div>
            <div className="comparison-item">
              <dt>Velocity at the narrowing, difference (ratio)</dt>
              <dd data-testid="comparison-velocity">
                {signed(comparison.stenosis_velocity_difference_m_s, 3)} m/s (
                {comparison.stenosis_velocity_ratio.toFixed(2)}x)
              </dd>
            </div>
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
            The overall status comes from synthetic, non-clinical thresholds on the pressure-drop ratio -- not a
            diagnosis. Flow is the imposed input of this 0D model, so patient and reference flow are identical and the
            flow difference is always zero.
          </p>
        </>
      )}
    </section>
  );
}
