/**
 * Core Phase 1 frontend foundation: displays the currently-selected
 * patient's identifying research-record fields (Core Phase 1 frontend
 * structure: "PATIENT" as the top of the
 * patient -> procedure -> vessel/stent -> monitoring session ->
 * simulation -> live data -> ML hierarchy). Purely presentational,
 * same boundary convention as every MVP display component -- receives
 * a `Patient | null` prop, has no API/fetch knowledge of its own.
 *
 * Not yet mounted into `App.tsx`/`SimulationPanel.tsx` (the frozen
 * MVP dashboard) -- see this Core Phase 1 task's own final report for
 * why: assembling the patient -> ... -> ML hierarchy into one
 * dashboard is explicitly Core Phase 3 ("Clinical-style monitoring
 * dashboard") scope, not Phase 1 foundation scope.
 *
 * RESEARCH-PROTOTYPE SAFETY NOTE: `patient.label` is a synthetic
 * research-record identifier, never a real patient's legal name (see
 * `api/coreTypes.ts`'s own `Patient` docstring).
 */
import type { Patient } from "../../api/coreTypes";

export interface PatientHeaderProps {
  patient: Patient | null;
}

export function PatientHeader({ patient }: PatientHeaderProps) {
  return (
    <section aria-label="Patient" className="card" data-testid="patient-header">
      <h2>Patient</h2>
      {patient ? (
        <div className="readout-grid">
          <div className="readout">
            <div className="readout-label">Label</div>
            <div className="readout-value" data-testid="patient-label">
              {patient.label}
            </div>
          </div>
          <div className="readout">
            <div className="readout-label">Age</div>
            <div className="readout-value">{patient.age_years ?? "--"}</div>
          </div>
          <div className="readout">
            <div className="readout-label">Sex</div>
            <div className="readout-value">{patient.sex ?? "--"}</div>
          </div>
          <div className="readout">
            <div className="readout-label">Patient ID</div>
            <div className="readout-value" style={{ fontSize: "0.7rem" }}>
              {patient.patient_id}
            </div>
          </div>
        </div>
      ) : (
        <p className="ml-placeholder" data-testid="patient-header-empty">
          No patient selected.
        </p>
      )}
    </section>
  );
}
