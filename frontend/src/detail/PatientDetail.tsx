/**
 * The patient detail view: one patient, opened from a ward card. It shows the header (name, ID,
 * stent, status, the live ML assessment and its disagreement note, and the alarm actions), the six
 * KPI cards, and the patient-against-healthy chart with metric and time-window controls.
 *
 * It attaches to the patient's existing ward session stream (`/simulation/{id}/stream`), so no
 * second simulation runs. The history comes from `GET /simulation/{id}/history`. The critical banner
 * is rendered by the app above this view, so alarms for other patients stay visible here too.
 */
import { useEffect, useMemo, useState } from "react";

import type { ComparisonFrame } from "../api/types";
import type { WardAlarmView, WardPatient, WardThresholds } from "../api/wardTypes";
import { MethodDisagreementNote } from "../components/MethodDisagreement";
import { useSimulationStream } from "../hooks/useSimulationStream";
import type { WardActions } from "../hooks/useWardActions";
import { BADGE_LABEL, badgeFor } from "../wardStatus";
import { criticalLabel, SYNTHETIC_THRESHOLD_NOTE, warningLabel } from "../thresholdLabels";
import { KpiCards } from "./KpiCards";
import { PatientInsights } from "./PatientInsights";
import { SignalChart } from "./SignalChart";
import { alarmMarkers, chartPointsFor, computeKpis, METRICS, type MetricId, pointsInWindow, WINDOWS, type WindowId } from "./series";
import { usePatientSeries } from "./usePatientSeries";

export interface PatientDetailProps {
  /** The patient from the shared ward summary; `null` when the summary does not list them. */
  patient: WardPatient | null;
  thresholds: WardThresholds | null;
  /** Every active alarm in the ward, for the header actions. */
  alarms: WardAlarmView[];
  /** The alarm log of this run, for the markers and the time since the last alarm. */
  log: WardAlarmView[];
  actions: WardActions;
  onBack: () => void;
  /** The current time in ms, so the elapsed times advance. */
  now: number;
}

const DEFAULT_THRESHOLDS: WardThresholds = { warning_deviation_pct: 8, critical_deviation_pct: 225, warning_narrowing_pct: 10, critical_narrowing_pct: 50, clear_after_s: 10 };

function shortId(id: string): string {
  return id.slice(0, 8);
}

function DetailHeader({
  patient,
  mlClass,
  comparison,
  activeAlarm,
  actions,
}: {
  patient: WardPatient;
  mlClass: string | null;
  comparison: ComparisonFrame | null;
  activeAlarm: WardAlarmView | null;
  actions: WardActions;
}) {
  const badge = badgeFor(patient.status);
  const busy = activeAlarm !== null && actions.pendingId === activeAlarm.id;
  return (
    <header className="detail-header" data-testid="detail-header">
      <div className="detail-title">
        <h2 id="detail-title">{patient.name}</h2>
        <span className="ward-tile-patient-id" title={patient.patient_id}>
          ID {shortId(patient.patient_id)}
        </span>
        <span className="detail-stent">{patient.stent_model ?? "No stent recorded"}</span>
      </div>

      <div className="detail-badges">
        <span className="ward-tile-badge" data-badge={badge} data-testid="detail-status-badge">
          {BADGE_LABEL[badge]}
        </span>
        <span className="detail-ml" data-testid="detail-ml-badge">
          <span className="detail-ml-label">ML assessment</span>
          <span className="detail-ml-class">{mlClass ?? "warming up"}</span>
          <span className="detail-ml-note">model prediction, not a diagnosis</span>
        </span>
        {activeAlarm?.doctor_notified_at && <span className="ward-chip">Doctor notified</span>}
      </div>

      {comparison && <MethodDisagreementNote comparison={comparison} showLimitationLink={false} />}

      {activeAlarm && (
        <div className="detail-actions">
          {activeAlarm.doctor_notified_at === null && (
            <button
              type="button"
              className="btn"
              onClick={() => actions.notifyDoctor(activeAlarm)}
              disabled={busy}
              aria-label={`Notify doctor about the ${activeAlarm.level} alarm for ${patient.name}`}
            >
              Notify doctor
            </button>
          )}
          {activeAlarm.acknowledged ? (
            <span className="ward-alarm-acked">Acknowledged</span>
          ) : (
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => actions.acknowledge(activeAlarm)}
              disabled={busy}
              aria-label={`Acknowledge ${activeAlarm.level} alarm for ${patient.name}`}
            >
              Acknowledge
            </button>
          )}
        </div>
      )}
      {actions.actionError && (
        <div role="alert" className="alert state-message" data-testid="detail-error">
          {actions.actionError}
        </div>
      )}
    </header>
  );
}

export function PatientDetail({ patient, thresholds, alarms, log, actions, onBack, now }: PatientDetailProps) {
  const sessionId = patient?.simulation_session_id ?? null;
  const { connect, latestFrame } = useSimulationStream();
  const { points, beats, historyState } = usePatientSeries(sessionId, latestFrame);
  const [metric, setMetric] = useState<MetricId>("deviation");
  const [windowId, setWindowId] = useState<WindowId>("5m");

  useEffect(() => {
    if (sessionId !== null) connect(`/simulation/${sessionId}/stream`);
  }, [sessionId, connect]);

  const patientLog = useMemo(
    () => (patient ? log.filter((alarm) => alarm.patient_id === patient.patient_id) : []),
    [log, patient]
  );
  const patientActive = useMemo(
    () => (patient ? alarms.find((alarm) => alarm.patient_id === patient.patient_id) ?? null : null),
    [alarms, patient]
  );
  const chartPoints = useMemo(
    () => chartPointsFor(metric, pointsInWindow(points, windowId), pointsInWindow(beats, windowId)),
    [metric, points, beats, windowId]
  );
  const markers = useMemo(() => alarmMarkers(patientLog, points), [patientLog, points]);
  const kpis = useMemo(() => computeKpis(points, patientLog, now), [points, patientLog, now]);

  if (patient === null) {
    return (
      <section className="patient-detail" data-testid="patient-detail">
        <button type="button" className="btn" onClick={onBack} data-testid="detail-back">
          Back to ward
        </button>
        <p className="state-message">This patient is not in the ward. Start the ward, or go back and choose another card.</p>
      </section>
    );
  }

  const metricInfo = METRICS.find((m) => m.id === metric) ?? METRICS[0];
  const comparison = latestFrame?.comparison ?? null;
  const mlClass = latestFrame?.ml_prediction?.flow_state ?? null;
  const limits = thresholds ?? DEFAULT_THRESHOLDS;
  const label = `${metricInfo.label} for ${patient.name}, patient solid and healthy reference dashed, ${WINDOWS.find((w) => w.id === windowId)?.label ?? ""}`;

  return (
    <section className="patient-detail" aria-labelledby="detail-title" data-testid="patient-detail">
      <div className="detail-toolbar">
        <button type="button" className="btn" onClick={onBack} data-testid="detail-back">
          Back to ward
        </button>
      </div>

      <DetailHeader
        patient={patient}
        mlClass={mlClass}
        comparison={comparison}
        activeAlarm={patientActive}
        actions={actions}
      />

      <KpiCards kpis={kpis} thresholds={limits} />

      <div className="card detail-chart-card">
        <div className="detail-controls">
          <div className="detail-group" role="group" aria-label="Metric">
            {METRICS.map((m) => (
              <button
                key={m.id}
                type="button"
                className="btn"
                aria-pressed={metric === m.id}
                onClick={() => setMetric(m.id)}
                data-testid={`detail-metric-${m.id}`}
              >
                {m.label}
              </button>
            ))}
          </div>
          <div className="detail-group" role="group" aria-label="Time window">
            {WINDOWS.map((w) => (
              <button
                key={w.id}
                type="button"
                className="btn"
                aria-pressed={windowId === w.id}
                onClick={() => setWindowId(w.id)}
                data-testid={`detail-window-${w.id}`}
              >
                {w.label}
              </button>
            ))}
          </div>
        </div>

        {historyState === "error" && (
          <p className="detail-note" role="status">
            Could not load the earlier history. Live readings still appear.
          </p>
        )}
        {historyState === "loading" && points.length === 0 && (
          <p className="detail-note" role="status">
            Loading the history...
          </p>
        )}

        <SignalChart points={chartPoints} metric={metric} thresholds={limits} markers={markers} label={label} />

        <div className="detail-legend" data-testid="detail-legend">
          <p>
            Solid line: this patient. Dashed line: healthy reference (simulated). Shading: amber while deviating, red while
            significantly deviating. Triangles: logged alarms; hover one to read it.
            {metric !== "deviation" && " Pressure, flow and velocity are per-cardiac-cycle means, with a band for the min to max within the cycle."}
          </p>
          <p data-testid="detail-threshold-labels">
            {warningLabel(limits)}. {criticalLabel(limits)}.
          </p>
          <p className="detail-note-synthetic">{SYNTHETIC_THRESHOLD_NOTE}</p>
        </div>
        <p className="detail-unit">Units: {metricInfo.unit}</p>
      </div>

      <PatientInsights
        points={points}
        alarms={patientLog}
        nowMs={now}
        warningDeviationPct={limits.warning_deviation_pct}
      />
    </section>
  );
}
