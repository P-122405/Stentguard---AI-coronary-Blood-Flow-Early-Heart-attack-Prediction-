/**
 * The alarm log: every alarm of this run, newest first, with its status. "Active only" hides
 * resolved alarms. Acknowledge is offered on active alarms that nobody has acknowledged yet.
 *
 * The rows come from the ward summary (at most 200, the backend's cap). Nothing is kept here.
 */
import { useState } from "react";

import type { WardAlarmView } from "../../api/wardTypes";
import {
  LEVEL_LABEL,
  STATUS_LABEL,
  alarmStatusOf,
  filterLog,
  type LogFilter,
} from "../../alarms/alarmRules";
import type { WardThresholds } from "../../api/wardTypes";
import { levelLabel } from "../../thresholdLabels";
import { formatDeviation } from "../../wardStatus";

export interface AlarmLogProps {
  entries: WardAlarmView[];
  /** Labels the level badges with what the threshold means. */
  thresholds?: WardThresholds | null;
  onAcknowledge: (alarm: WardAlarmView) => void;
  pendingId: string | null;
}

function formatTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleTimeString();
}

export function AlarmLog({ entries, thresholds = null, onAcknowledge, pendingId }: AlarmLogProps) {
  const [filter, setFilter] = useState<LogFilter>("active");
  const rows = filterLog(entries, filter);

  return (
    <section className="card ward-log" aria-labelledby="ward-log-title" data-testid="ward-log">
      <div className="ward-log-head">
        <h2 id="ward-log-title">Alarm log</h2>
        <div className="ward-log-filter" role="group" aria-label="Show alarms">
          <button
            type="button"
            className="btn"
            aria-pressed={filter === "active"}
            onClick={() => setFilter("active")}
            data-testid="ward-log-filter-active"
          >
            Active only
          </button>
          <button
            type="button"
            className="btn"
            aria-pressed={filter === "all"}
            onClick={() => setFilter("all")}
            data-testid="ward-log-filter-all"
          >
            All
          </button>
        </div>
      </div>

      {rows.length === 0 ? (
        <p className="state-message" data-testid="ward-log-empty">
          {filter === "active" ? "No active alarms." : "No alarms yet in this run."}
        </p>
      ) : (
        <div className="ward-log-scroll">
          <table className="ward-log-table" data-testid="ward-log-table">
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Patient</th>
                <th scope="col">Metric</th>
                <th scope="col">Value</th>
                <th scope="col">Level</th>
                <th scope="col">Status</th>
                <th scope="col">
                  <span className="visually-hidden">Action</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.map((alarm) => {
                const status = alarmStatusOf(alarm);
                return (
                  <tr key={alarm.id} data-testid={`ward-log-row-${alarm.id}`} data-status={status} data-level={alarm.level}>
                    <td>{formatTime(alarm.raised_at)}</td>
                    <td>{alarm.patient_name}</td>
                    <td>{alarm.metric}</td>
                    <td className="ward-log-value">{formatDeviation(alarm.value_pct)}</td>
                    <td>
                      <span
                        className="ward-log-level"
                        data-level={alarm.level}
                        title={thresholds ? levelLabel(alarm.level, thresholds) : undefined}
                      >
                        {LEVEL_LABEL[alarm.level]}
                      </span>
                    </td>
                    <td>
                      <span className="ward-log-status">{STATUS_LABEL[status]}</span>
                      {status === "resolved" && alarm.clear_reason && (
                        <span className="ward-log-reason">{alarm.clear_reason}</span>
                      )}
                      {alarm.doctor_notified_at !== null && <span className="ward-chip">Doctor notified</span>}
                    </td>
                    <td>
                      {status === "active" && (
                        <button
                          type="button"
                          className="btn btn-primary"
                          onClick={() => onAcknowledge(alarm)}
                          disabled={pendingId === alarm.id}
                          aria-label={`Acknowledge ${LEVEL_LABEL[alarm.level].toLowerCase()} alarm for ${alarm.patient_name}`}
                        >
                          Acknowledge
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
