/**
 * Core Phase 1 frontend foundation: displays one procedure's summary
 * fields (Core Phase 1 frontend structure: "PROCEDURE", second in the
 * patient -> procedure -> ... hierarchy). Purely presentational, same
 * boundary convention as `PatientHeader` -- see that component's own
 * docstring for the shared rationale (not yet mounted into the frozen
 * MVP dashboard; Core Phase 3 scope).
 */
import type { Procedure } from "../../api/coreTypes";

export interface ProcedureSummaryProps {
  procedure: Procedure | null;
}

export function ProcedureSummary({ procedure }: ProcedureSummaryProps) {
  return (
    <section aria-label="Procedure" className="card" data-testid="procedure-summary">
      <h2>Procedure</h2>
      {procedure ? (
        <div className="readout-grid">
          <div className="readout">
            <div className="readout-label">Type</div>
            <div className="readout-value" data-testid="procedure-type">
              {procedure.procedure_type}
            </div>
          </div>
          <div className="readout">
            <div className="readout-label">Target vessel</div>
            <div className="readout-value">{procedure.target_vessel}</div>
          </div>
          <div className="readout">
            <div className="readout-label">Performed at</div>
            <div className="readout-value" style={{ fontSize: "0.8rem" }}>
              {procedure.performed_at}
            </div>
          </div>
          <div className="readout">
            <div className="readout-label">Status</div>
            <div className="readout-value">{procedure.status}</div>
          </div>
        </div>
      ) : (
        <p className="ml-placeholder" data-testid="procedure-summary-empty">
          No procedure selected.
        </p>
      )}
    </section>
  );
}
