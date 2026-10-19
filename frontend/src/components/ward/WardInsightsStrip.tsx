/**
 * A compact strip above the patient grid: how many patients are in each status, the unacknowledged
 * critical alarm that has waited longest, and the patient whose deviation is rising fastest. Each named
 * patient is a button that opens their detail view. Computed by insights/wardInsights.ts.
 */
import type { WardPatient, WardAlarmView } from "../../api/wardTypes";
import {
  currentDeviation,
  fastestRising,
  formatStatusCounts,
  longestWaitingCritical,
  statusCounts,
  waitingText,
} from "../../insights/wardInsights";

export interface WardInsightsStripProps {
  patients: ReadonlyArray<WardPatient>;
  alarms: ReadonlyArray<WardAlarmView>;
  nowMs: number;
  onOpen: (patient: WardPatient) => void;
}

export function WardInsightsStrip({ patients, alarms, nowMs, onOpen }: WardInsightsStripProps) {
  if (patients.length === 0) return null;
  const counts = statusCounts(patients);
  const waiting = longestWaitingCritical(alarms, nowMs);
  const waitingPatient = waiting === null ? null : (patients.find((p) => p.patient_id === waiting.alarm.patient_id) ?? null);
  const unacknowledged = alarms.filter((a) => a.level === "critical" && !a.acknowledged && a.cleared_at === null).length;
  const rising = fastestRising(patients);

  return (
    <section className="ward-insights" aria-label="Ward insights" data-testid="ward-insights">
      <p className="ward-insights-counts" data-testid="ward-insights-counts">
        {formatStatusCounts(counts)}
      </p>

      {waiting !== null && waitingPatient !== null && (
        <button
          type="button"
          className="ward-insight"
          onClick={() => onOpen(waitingPatient)}
          data-testid="ward-insight-waiting"
        >
          <span className="ward-insight-label">
            {unacknowledged === 1 ? "1 critical unacknowledged" : `${unacknowledged} critical unacknowledged`}
          </span>
          <span className="ward-insight-detail">{waitingText(waiting, waitingPatient.name)}</span>
        </button>
      )}

      {rising !== null && (
        <button
          type="button"
          className="ward-insight"
          onClick={() => onOpen(rising.patient)}
          data-testid="ward-insight-rising"
        >
          <span className="ward-insight-label">Rising fastest</span>
          <span className="ward-insight-detail">
            {rising.patient.name}: {currentDeviation(rising.patient)}, +{rising.pctPerMin.toFixed(1)}%/min
          </span>
        </button>
      )}
    </section>
  );
}
