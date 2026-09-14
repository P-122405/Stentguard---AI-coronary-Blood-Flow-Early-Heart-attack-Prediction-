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
 *
 * Real-time monitoring layer: adds an explicit stent summary line
 * (deployment state, effectiveness, location -- each "if available",
 * never fabricated when the field is `null`) alongside the pre-existing
 * lesion summary line, and a location for the lesion when recorded.
 * Both stay clinical, recorded-metadata displays -- distinct from (and
 * never conflated with) `VesselCanvas`'s live, backend-derived stenosis
 * highlight/stent overlay, which is simulation-geometry-driven, not
 * this recorded-metadata-driven.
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
              {vesselState.lesions[0].length_mm} mm
              {vesselState.lesions[0].location_frac !== null &&
                ` at ${(vesselState.lesions[0].location_frac * 100).toFixed(0)}% along the vessel`}{" "}
              (simulated/research estimate, not a measured value).
            </p>
          )}
          {vesselState.stents.length > 0 && (
            <p className="card-note" data-testid="vessel-stent-summary">
              {vesselState.stents[0].model_name ?? "Stent"}: {vesselState.stents[0].deployment_state}
              {vesselState.stents[0].effectiveness !== null &&
                `, ${(vesselState.stents[0].effectiveness * 100).toFixed(0)}% effectiveness`}
              {vesselState.stents[0].location_frac !== null &&
                `, at ${(vesselState.stents[0].location_frac * 100).toFixed(0)}% along the vessel`}{" "}
              (reduced-order simulation parameter, not a device specification).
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
