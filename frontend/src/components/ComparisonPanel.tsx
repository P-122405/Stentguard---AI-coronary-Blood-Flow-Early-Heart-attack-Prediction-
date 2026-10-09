/**
 * Monitoring redesign: patient vs. "Healthy reference (simulated)".
 * Shows the backend-computed `StreamFrame.comparison` block as-is --
 * nothing here is recomputed -- plus the elapsed monitoring time as a
 * running clock (the stream's own monotonic `t`, which is paced 1:1
 * with wall-clock time and excludes paused time).
 *
 * The overall status is conveyed by text and a symbol as well as
 * colour, so it never relies on colour alone. Its thresholds are
 * synthetic and non-clinical (backend/app/services/comparison.py).
 */
import type { ComparisonFrame, ComparisonStatus } from "../api/types";

const STATUS_SYMBOL: Record<ComparisonStatus, string> = {
  "within healthy range": "✓", // check mark
  deviating: "!",
  "significantly deviating": "!!",
};

const STATUS_TONE: Record<ComparisonStatus, string> = {
  "within healthy range": "ok",
  deviating: "warn",
  "significantly deviating": "danger",
};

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

export interface ComparisonPanelProps {
  comparison: ComparisonFrame | null;
  /** The latest frame's `t`, or `null` before the first frame. */
  elapsedSeconds: number | null;
  /** True while a session is starting/running/paused. */
  active: boolean;
}

export function ComparisonPanel({ comparison, elapsedSeconds, active }: ComparisonPanelProps) {
  return (
    <section aria-label="Comparison with healthy reference" className="card" data-testid="comparison-panel">
      <div className="card-header">
        <h2>Comparison with healthy reference</h2>
        <span className="elapsed-clock" data-testid="elapsed-clock" aria-label="Elapsed monitoring time">
          {elapsedSeconds === null ? "--:--" : formatElapsed(elapsedSeconds)}
        </span>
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
            className="comparison-status"
            data-tone={STATUS_TONE[comparison.status]}
            data-testid="comparison-status"
            role="status"
          >
            <span className="comparison-status-symbol" aria-hidden="true">
              {STATUS_SYMBOL[comparison.status]}
            </span>
            <span>
              Overall status: <strong>{comparison.status}</strong>
            </span>
          </div>

          <dl className="comparison-grid">
            <div className="comparison-item">
              <dt>Pressure difference</dt>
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
            <div className="comparison-item">
              <dt>Pressure drop, patient / reference</dt>
              <dd data-testid="comparison-pressure-drops">
                {comparison.patient_pressure_drop_mmhg.toFixed(3)} / {comparison.reference_pressure_drop_mmhg.toFixed(3)}{" "}
                mmHg
              </dd>
            </div>
            <div className="comparison-item">
              <dt>Pressure-drop ratio</dt>
              <dd data-testid="comparison-ratio">{comparison.pressure_drop_ratio.toFixed(2)}x</dd>
            </div>
            <div className="comparison-item">
              <dt>ML class (patient)</dt>
              <dd data-testid="comparison-ml">
                {comparison.ml_flow_state === null
                  ? "warming up"
                  : `${comparison.ml_flow_state} (confidence ${(comparison.ml_confidence ?? 0).toFixed(2)})`}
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
