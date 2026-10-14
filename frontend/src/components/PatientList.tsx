/**
 * Monitoring redesign: the dashboard's entry point. Lists every patient
 * from `GET /monitoring/patient-overview` as a card: label, the progressive
 * tag where relevant, vessel and stent summary (model, stent effectiveness,
 * the narrowing left after the stent -- computed by the backend, never here),
 * and the backend's physics comparison status as a badge with symbol and text.
 *
 * Cards are sorted most serious first (significantly deviating, deviating,
 * within healthy range), then patients that cannot be monitored, each group
 * by name. Purely presentational: the parent owns the fetch and the selection.
 *
 * A patient without a vessel or without a deployed stent can still be
 * selected (to see why), but is marked "Cannot be monitored" with the
 * backend's own reason; the parent disables Start Monitoring for it.
 */
import { useState } from "react";

import type { PatientOverviewEntry } from "../api/coreTypes";
import { PROGRESSION_LABEL } from "../progression";
import { STATUS_TONE, StatusIcon } from "./ComparisonPanel";

export const SEED_COMMAND = "python scripts/seed_demo_patients.py";

export interface PatientListProps {
  patients: PatientOverviewEntry[];
  loading: boolean;
  error: string | null;
  /** Retries the patient-list request after an error. */
  onRetry?: () => void;
  selectedPatientId: string | null;
  onSelect: (entry: PatientOverviewEntry) => void;
  /** Selection is locked while a monitoring session is active. */
  disabled: boolean;
}

/** Higher is more serious. Patients with no status (cannot be monitored) sort last. */
const SEVERITY_RANK: Record<string, number> = {
  "significantly deviating": 2,
  deviating: 1,
  "within healthy range": 0,
};

function severityRank(entry: PatientOverviewEntry): number {
  if (entry.comparison_status === null) return -1;
  return SEVERITY_RANK[entry.comparison_status] ?? -1;
}

/** Most serious first, then by name. Returns a new array; the input is not mutated. */
export function sortPatientsBySeverity(patients: PatientOverviewEntry[]): PatientOverviewEntry[] {
  return [...patients].sort((a, b) => severityRank(b) - severityRank(a) || a.label.localeCompare(b.label));
}

function formatPct(value: number | null): string {
  return value === null ? "--" : `${value.toFixed(0)}%`;
}

function formatEffectiveness(value: number | null): string {
  return value === null ? "--" : value.toFixed(2);
}

/** Placeholder cards with the same footprint as the real ones, shown while the list loads. */
function PatientListSkeleton() {
  return (
    <div className="patient-list patient-list-skeleton" aria-busy="true" data-testid="patient-list-skeleton">
      <span className="visually-hidden">Loading patients...</span>
      {[0, 1, 2].map((i) => (
        <div key={i} className="skeleton-card" aria-hidden="true">
          <span className="skeleton-line skeleton-line-title" />
          <span className="skeleton-line skeleton-line-badge" />
          <span className="skeleton-line" />
          <span className="skeleton-line" />
        </div>
      ))}
    </div>
  );
}

/** The seed command, in a code block with a copy button. Copy is best-effort: if the clipboard is blocked, the command stays selectable. */
export function CopyCommand({ command }: { command: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(command);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };
  return (
    <div className="copy-command">
      <code data-testid="copy-command-text">{command}</code>
      <button type="button" className="btn" onClick={copy} data-testid="copy-command-button">
        {copied ? "Copied" : "Copy command"}
      </button>
    </div>
  );
}

export function PatientList({ patients, loading, error, onRetry, selectedPatientId, onSelect, disabled }: PatientListProps) {
  const sorted = sortPatientsBySeverity(patients);
  return (
    <section aria-label="Patients" className="card" data-testid="patient-list">
      <div className="card-header">
        <h2>Patients</h2>
      </div>
      <p className="card-note">
        Most serious first. Select a patient to open their analysis; monitoring starts straight away. Every record here is
        synthetic (simulated) data, not a real patient.
      </p>

      {error && (
        <div role="alert" className="alert state-message" data-testid="patient-list-error">
          <span>
            Could not load patients. Check that the backend is running. Details: {error}
          </span>
          {onRetry && (
            <button type="button" className="btn" onClick={onRetry} data-testid="patient-list-retry">
              Retry
            </button>
          )}
        </div>
      )}
      {loading && !error && patients.length === 0 && <PatientListSkeleton />}
      {!loading && !error && patients.length === 0 && (
        <div className="state-message" data-testid="patient-list-empty">
          <p>No patients yet. Add the five demonstration patients from the repository root with this command:</p>
          <CopyCommand command={SEED_COMMAND} />
        </div>
      )}

      {sorted.length > 0 && (
        <ul className="patient-list" role="listbox" aria-label="Select a patient to monitor">
          {sorted.map((patient) => {
            const selected = patient.patient_id === selectedPatientId;
            return (
              <li key={patient.patient_id}>
                <button
                  type="button"
                  role="option"
                  aria-selected={selected}
                  className="patient-row"
                  data-selected={selected}
                  data-testid={`patient-row-${patient.patient_id}`}
                  onClick={() => onSelect(patient)}
                  disabled={disabled && !selected}
                >
                  <span className="patient-row-top">
                    <span className="patient-row-label">{patient.label}</span>
                    {patient.progression_final_effectiveness !== null && (
                      <span className="tag tag-progressive" data-testid="patient-progressive-tag" title={PROGRESSION_LABEL}>
                        progressive
                      </span>
                    )}
                  </span>
                  {patient.comparison_status !== null && (
                    <span
                      className="status-chip patient-row-status"
                      data-tone={STATUS_TONE[patient.comparison_status]}
                      data-testid="patient-status"
                    >
                      <StatusIcon status={patient.comparison_status} />
                      {` ${patient.comparison_status}`}
                      {patient.pressure_drop_ratio !== null && ` (pressure drop ${patient.pressure_drop_ratio.toFixed(2)}x)`}
                    </span>
                  )}
                  <dl className="patient-row-facts">
                    <div>
                      <dt>Vessel</dt>
                      <dd>{patient.vessel_name ?? "--"}</dd>
                    </div>
                    <div>
                      <dt>Stent</dt>
                      <dd>{patient.stent_model ?? "--"}</dd>
                    </div>
                    <div>
                      <dt>Effectiveness</dt>
                      <dd>{formatEffectiveness(patient.stent_effectiveness)}</dd>
                    </div>
                    <div className="patient-row-residual">
                      <dt>Narrowing after stent</dt>
                      <dd data-testid="patient-residual-stenosis">{formatPct(patient.residual_stenosis_pct)}</dd>
                    </div>
                  </dl>
                  {patient.progression_final_effectiveness !== null && (
                    <span className="patient-row-progression" data-testid="patient-progression">
                      {PROGRESSION_LABEL}: effectiveness {patient.stent_effectiveness?.toFixed(2)} to{" "}
                      {patient.progression_final_effectiveness.toFixed(2)} over {patient.progression_duration_s?.toFixed(0)} s
                      ({patient.progression_shape}). The status shown is the starting one.
                    </span>
                  )}
                  {!patient.monitorable && (
                    <span className="patient-row-warning" data-testid="patient-not-monitorable">
                      Cannot be monitored: {patient.not_monitorable_reason}
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
