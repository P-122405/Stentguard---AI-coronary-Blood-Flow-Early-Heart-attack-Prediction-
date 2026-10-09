/**
 * Monitoring redesign: the dashboard's entry point. Lists every patient
 * from `GET /monitoring/patient-overview` with the facts a clinician-
 * style operator needs to pick one -- label, vessel, lesion severity
 * before the stent, stent effectiveness, the narrowing left after the
 * stent (computed by the backend, never here), stent model and
 * deployment state -- and lets
 * exactly one be selected. Purely presentational: the parent owns the
 * fetch and the selection.
 *
 * Each monitorable patient also shows their physics comparison status
 * (backend `comparison_status`: the status Start Monitoring will show,
 * constant over a session) as a badge with symbol and text, so the
 * patients are distinguishable before monitoring starts.
 *
 * A patient without a vessel or without a deployed stent can still be
 * selected (to see why), but is marked "Cannot be monitored" with the
 * backend's own reason; the parent disables Start Monitoring for it.
 */
import type { PatientOverviewEntry } from "../api/coreTypes";
import { PROGRESSION_LABEL } from "../progression";
import { STATUS_SYMBOL, STATUS_TONE } from "./ComparisonPanel";

export interface PatientListProps {
  patients: PatientOverviewEntry[];
  loading: boolean;
  error: string | null;
  selectedPatientId: string | null;
  onSelect: (entry: PatientOverviewEntry) => void;
  /** Selection is locked while a monitoring session is active. */
  disabled: boolean;
}

function formatPct(value: number | null): string {
  return value === null ? "--" : `${value.toFixed(0)}%`;
}

function formatEffectiveness(value: number | null): string {
  return value === null ? "--" : value.toFixed(2);
}

export function PatientList({ patients, loading, error, selectedPatientId, onSelect, disabled }: PatientListProps) {
  return (
    <section aria-label="Patients" className="card" data-testid="patient-list">
      <div className="card-header">
        <h2>Patients</h2>
      </div>
      <p className="card-note">
        Click a patient to open their analysis -- monitoring starts straight away. Every record here is synthetic
        (simulated) data, not a real patient.
      </p>

      {error && (
        <p role="alert" className="alert">
          Could not load patients: {error}
        </p>
      )}
      {loading && !error && <p className="ml-placeholder">Loading patients...</p>}
      {!loading && !error && patients.length === 0 && (
        <p className="ml-placeholder" data-testid="patient-list-empty">
          No patients yet. Run <code>python scripts/seed_demo_patients.py</code> to add Patients A-D, or
          add one under Add patient below.
        </p>
      )}

      {patients.length > 0 && (
        <ul className="patient-list" role="listbox" aria-label="Select a patient to monitor">
          {patients.map((patient) => {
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
                  <span className="patient-row-label">
                    {patient.label}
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
                      <span aria-hidden="true">{STATUS_SYMBOL[patient.comparison_status]}</span>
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
                      <dt>Lesion before stent</dt>
                      <dd>{formatPct(patient.lesion_severity_pct)}</dd>
                    </div>
                    <div>
                      <dt>Effectiveness</dt>
                      <dd>{formatEffectiveness(patient.stent_effectiveness)}</dd>
                    </div>
                    <div className="patient-row-residual">
                      <dt>Narrowing after stent</dt>
                      <dd data-testid="patient-residual-stenosis">{formatPct(patient.residual_stenosis_pct)}</dd>
                    </div>
                    <div>
                      <dt>Stent</dt>
                      <dd>{patient.stent_model ?? "--"}</dd>
                    </div>
                    <div>
                      <dt>Deployment</dt>
                      <dd>{patient.stent_deployment_state ?? "--"}</dd>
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
