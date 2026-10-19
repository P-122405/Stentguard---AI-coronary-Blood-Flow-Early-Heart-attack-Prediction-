/**
 * The critical banner: every active critical alarm, pinned to the top of the ward panel and
 * stacked worst first. The caller sorts the alarms (see `criticalStack` in alarmRules.ts); this
 * component shows them in the order it is given.
 *
 * Each row names the patient, its metric and current deviation, how long the alarm has run, and
 * the two actions: notify a doctor (logged only, nothing is sent) and acknowledge (stops the
 * sound for this alarm; the row stays until the patient is back in the healthy range).
 */
import type { WardAlarmView, WardPatient } from "../../api/wardTypes";
import { formatElapsed } from "../../alarms/alarmRules";
import { deviationPct, formatDeviation } from "../../wardStatus";

export interface CriticalBannerProps {
  /** Active critical alarms, worst first. */
  alarms: WardAlarmView[];
  patients: WardPatient[];
  /** Current time in ms, so the elapsed times advance. */
  now: number;
  onAcknowledge: (alarm: WardAlarmView) => void;
  onNotifyDoctor: (alarm: WardAlarmView) => void;
  pendingId: string | null;
}

function elapsedText(raisedAt: string, now: number): string {
  const started = Date.parse(raisedAt);
  return Number.isNaN(started) ? "--" : formatElapsed(now - started);
}

export function CriticalBanner({ alarms, patients, now, onAcknowledge, onNotifyDoctor, pendingId }: CriticalBannerProps) {
  if (alarms.length === 0) return null;
  const patientById = new Map(patients.map((patient) => [patient.patient_id, patient]));
  const count = alarms.length === 1 ? "1 critical alarm" : `${alarms.length} critical alarms`;

  return (
    <section className="ward-critical" aria-label="Critical alarms" data-testid="ward-critical-banner">
      <h3 className="ward-critical-title">{count}</h3>
      <ol className="ward-critical-list">
        {alarms.map((alarm) => {
          const patient = patientById.get(alarm.patient_id);
          const deviation = formatDeviation(deviationPct(patient?.pressure_drop_ratio ?? null));
          const busy = pendingId === alarm.id;
          return (
            <li key={alarm.id} className="ward-critical-item" data-testid={`ward-critical-${alarm.id}`}>
              <span className="ward-critical-who">
                <strong>{alarm.patient_name}</strong>
                <span className="ward-critical-id" title={alarm.patient_id}>
                  ID {alarm.patient_id.slice(0, 8)}
                </span>
              </span>
              <span className="ward-critical-reading">
                {alarm.metric}: <strong data-testid={`ward-critical-deviation-${alarm.id}`}>{deviation}</strong>
              </span>
              <span className="ward-critical-since">Started {elapsedText(alarm.raised_at, now)} ago</span>
              <span className="ward-critical-actions">
                {alarm.doctor_notified_at !== null ? (
                  <span className="ward-chip" data-testid={`ward-critical-notified-${alarm.id}`}>
                    Doctor notified
                  </span>
                ) : (
                  <button
                    type="button"
                    className="btn"
                    onClick={() => onNotifyDoctor(alarm)}
                    disabled={busy}
                    aria-label={`Notify doctor about the critical alarm for ${alarm.patient_name}`}
                  >
                    Notify doctor
                  </button>
                )}
                {alarm.acknowledged ? (
                  <span className="ward-alarm-acked">Acknowledged</span>
                ) : (
                  <button
                    type="button"
                    className="btn btn-primary"
                    onClick={() => onAcknowledge(alarm)}
                    disabled={busy}
                    aria-label={`Acknowledge critical alarm for ${alarm.patient_name}`}
                  >
                    Acknowledge
                  </button>
                )}
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
