/**
 * Core Phase 1 frontend foundation: displays a vessel's geometry plus
 * its current lesion(s)/stent(s) (`GET /vessels/{id}/state`). Purely
 * presentational, same boundary convention as `PatientHeader` -- see
 * that component's own docstring for the shared rationale.
 *
 * IMPORTANT FUTURE-VISUALIZATION NOTE: this is a plain textual/tabular
 * summary, not a vessel drawing. The MVP's own `VesselCanvas`
 * (`components/VesselCanvas.tsx`) already renders a schematic Canvas
 * 2D vessel from a *simulation* `StreamFrame`, and its prop-driven,
 * physics-decoupled design (a pure function of `frame`/`stentPresent`
 * props, no API knowledge) already does not block a richer, patient/
 * vessel-driven visualization later -- extending `drawVessel`'s
 * rendering is a Core Phase 2+ concern, not a Phase 1 structural one,
 * and is intentionally not attempted here.
 */
import type { VesselState } from "../../api/coreTypes";

export interface VesselSummaryProps {
  vesselState: VesselState | null;
}

export function VesselSummary({ vesselState }: VesselSummaryProps) {
  return (
    <section aria-label="Vessel" className="card" data-testid="vessel-summary-core">
      <h2>Vessel</h2>
      {vesselState ? (
        <>
          <div className="readout-grid">
            <div className="readout">
              <div className="readout-label">Name</div>
              <div className="readout-value" data-testid="vessel-name">
                {vesselState.vessel.name}
              </div>
            </div>
            <div className="readout">
              <div className="readout-label">Baseline radius</div>
              <div className="readout-value">
                {vesselState.vessel.baseline_radius_mm}
                <span className="readout-unit">mm</span>
              </div>
            </div>
            <div className="readout">
              <div className="readout-label">Baseline length</div>
              <div className="readout-value">
                {vesselState.vessel.baseline_length_mm}
                <span className="readout-unit">mm</span>
              </div>
            </div>
            <div className="readout">
              <div className="readout-label">Lesions / Stents</div>
              <div className="readout-value" data-testid="vessel-lesion-stent-count">
                {vesselState.lesions.length} / {vesselState.stents.length}
              </div>
            </div>
          </div>
          {vesselState.lesions.length > 0 && (
            <p className="card-note" data-testid="vessel-lesion-summary">
              Modeled stenosis: {vesselState.lesions[0].severity_pct}% severity over{" "}
              {vesselState.lesions[0].length_mm} mm (simulated/research estimate, not a measured value).
            </p>
          )}
        </>
      ) : (
        <p className="ml-placeholder" data-testid="vessel-summary-core-empty">
          No vessel selected.
        </p>
      )}
    </section>
  );
}
