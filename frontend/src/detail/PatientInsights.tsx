/**
 * The patient's insights, below the detail chart: time in each status as one stacked bar, the alarm
 * counts, the peak deviation, how often the ML class and the physics agreed, and up to three plain-English
 * lines (only the ones that are true, most urgent first). All of it is computed by insights/patientInsights.ts.
 */
import type { SeriesPoint } from "../api/historyTypes";
import type { WardAlarmView } from "../api/wardTypes";
import { formatElapsed } from "../alarms/alarmRules";
import { formatDeviation } from "../wardStatus";
import {
  alarmCounts,
  buildPatientInsights,
  mlAgreement,
  peakDeviation,
  timeInStatus,
  type StatusBucket,
} from "../insights/patientInsights";

export interface PatientInsightsProps {
  points: ReadonlyArray<SeriesPoint>;
  alarms: ReadonlyArray<WardAlarmView>;
  nowMs: number;
  warningDeviationPct: number;
}

const BUCKETS: ReadonlyArray<{ id: StatusBucket; label: string }> = [
  { id: "normal", label: "Normal" },
  { id: "warning", label: "Warning" },
  { id: "critical", label: "Critical" },
];

function seconds(value: number): string {
  return formatElapsed(value * 1000);
}

export function PatientInsights({ points, alarms, nowMs, warningDeviationPct }: PatientInsightsProps) {
  const time = timeInStatus(points);
  const counts = alarmCounts(alarms);
  const peak = peakDeviation(points);
  const agreement = mlAgreement(points);
  const lines = buildPatientInsights({ points, alarms, nowMs, warningDeviationPct });
  const heldSpan = points.length > 1 ? points[points.length - 1].t - points[0].t : 0;

  return (
    <section className="card detail-insights" aria-labelledby="detail-insights-title" data-testid="detail-insights">
      <h3 id="detail-insights-title">Insights</h3>

      <div className="insight-status" data-testid="insight-status">
        <p className="insight-caption">
          {time.total > 0 ? `Time in each status over the last ${seconds(Math.min(heldSpan, 1800))}` : "Waiting for readings"}
        </p>
        {time.total > 0 && (
          <div className="insight-bar" role="img" aria-label="Time in each status">
            {BUCKETS.map((bucket) => {
              const share = (time[bucket.id] / time.total) * 100;
              if (share <= 0) return null;
              return (
                <span
                  key={bucket.id}
                  className="insight-bar-segment"
                  data-status={bucket.id}
                  style={{ width: `${share}%` }}
                  data-testid={`insight-bar-${bucket.id}`}
                />
              );
            })}
          </div>
        )}
        <ul className="insight-legend">
          {BUCKETS.map((bucket) => (
            <li key={bucket.id} data-status={bucket.id}>
              <span className="insight-swatch" aria-hidden="true" />
              {bucket.label}: <strong>{seconds(time[bucket.id])}</strong>
            </li>
          ))}
        </ul>
      </div>

      <dl className="insight-counts" data-testid="insight-counts">
        <div>
          <dt>Warnings</dt>
          <dd>{counts.warnings}</dd>
        </div>
        <div>
          <dt>Criticals</dt>
          <dd>{counts.criticals}</dd>
        </div>
        <div>
          <dt>Acknowledged</dt>
          <dd>{counts.acknowledged}</dd>
        </div>
        <div>
          <dt>Doctor notified</dt>
          <dd>{counts.doctorNotified}</dd>
        </div>
      </dl>

      <div className="insight-row" data-testid="insight-peak">
        <span className="insight-row-label">Peak deviation</span>
        <span>
          {peak === null
            ? "No reading yet"
            : `${formatDeviation(peak.pct)} at ${seconds(peak.t)}`}
        </span>
      </div>

      <div className="insight-row" data-testid="insight-agreement">
        <span className="insight-row-label">ML and physics</span>
        <span>
          {agreement.agreePct === null
            ? "No comparable readings yet"
            : `Agreed for ${Math.round(agreement.agreePct)}% of ${agreement.comparable} comparable readings`}
        </span>
      </div>

      <ul className="insight-lines" data-testid="insight-lines">
        {lines.length === 0 ? (
          <li className="insight-none">No notable pattern so far.</li>
        ) : (
          lines.map((line) => (
            <li key={line.id} data-insight={line.id}>
              {line.text}
            </li>
          ))
        )}
      </ul>
    </section>
  );
}
