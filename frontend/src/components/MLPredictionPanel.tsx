/**
 * Phase 6 Step 7: ML flow-state prediction panel (Section 24's own
 * `ml_prediction` payload; Section 42 MVP: "ML prediction panel").
 * Purely presentational -- receives simulation status/prediction/
 * error/model-version as props; has no API, WebSocket, or
 * `useSimulation()` knowledge of its own (mirrors `VesselCanvas`'s
 * Step 5 / `MetricsPanel`'s Step 6 boundary exactly).
 *
 * ARCHITECTURAL DECISION (Section 18 of the Step 7 brief): this panel
 * does NOT call `POST /ml/predict`. That endpoint requires the caller
 * to already supply a complete, correctly-ordered 17-value feature
 * window (`backend/app/schemas/inference.py::validate_inference_
 * request`) -- producing one would mean reimplementing Phase 3's
 * feature-window/warmup-cycle pipeline in the frontend, which this
 * project's own rules forbid ("do not reconstruct feature windows in
 * React"). The WebSocket stream's own `ml_prediction` field (Section
 * 24) is already produced by that exact real pipeline, server-side,
 * on every push (`backend/app/services/simulation_stream.py
 * ::_latest_ml_prediction`, which calls the same singleton
 * `InferenceService` `POST /ml/predict` uses) -- it is already the
 * single authoritative prediction mechanism, so this panel simply
 * displays `latestFrame.ml_prediction` (passed down as `prediction`)
 * rather than requesting a second, competing one.
 *
 * `modelVersion` is optional, real, already-existing data
 * (`GET /ml/models`, wired by `SimulationPanel` -- see its own
 * docstring) -- never fabricated when absent.
 */
import type { MLPredictionFrame } from "../api/types";
import type { SimulationStatus } from "../hooks/useSimulation";

export interface MLPredictionPanelProps {
  status: SimulationStatus;
  /** The real, already-computed `latestFrame.ml_prediction` -- `null` before the first completed window. */
  prediction: MLPredictionFrame | null;
  /** The real, sanitized `useSimulation().error` -- never a stack trace or filesystem path. */
  error: string | null;
  /** From `GET /ml/models`, or `null` if not yet known/available. */
  modelVersion: string | null;
}

export function MLPredictionPanel({ status, prediction, error, modelVersion }: MLPredictionPanelProps) {
  return (
    <section aria-label="ML flow-state prediction" data-testid="ml-prediction-panel" className="card">
      <h2>ML Prediction</h2>
      {renderBody({ status, prediction, error, modelVersion })}
    </section>
  );
}

function renderBody({ status, prediction, error, modelVersion }: MLPredictionPanelProps) {
  if (status === "idle") {
    return (
      <p className="ml-placeholder" data-testid="ml-idle">
        Start a simulation to see ML predictions.
      </p>
    );
  }

  if (status === "error") {
    return (
      <p role="alert" className="alert" data-testid="ml-error">
        {error ?? "The simulation encountered an error."}
      </p>
    );
  }

  if (prediction) {
    const confidencePct = prediction.confidence * 100;
    return (
      <>
        <div data-testid="ml-available">
          <div className="readout-label">Predicted flow state</div>
          <span className="ml-flow-state">
            <span className="ml-flow-dot" data-flow={prediction.flow_state} />
            <span data-testid="ml-flow-state">{prediction.flow_state}</span>
          </span>

          <div className="confidence-track" aria-hidden="true">
            <div className="confidence-fill" style={{ width: `${confidencePct}%` }} />
          </div>

          <div className="ml-meta-row">
            <span>Model confidence</span>
            <span className="value" data-testid="ml-confidence">
              {confidencePct.toFixed(1)}%
            </span>
          </div>

          {modelVersion && (
            <div className="ml-meta-row">
              <span>Model version</span>
              <span className="value" data-testid="ml-model-version">
                {modelVersion}
              </span>
            </div>
          )}
        </div>
        <p className="card-note">
          Model confidence from a classifier trained only on synthetic simulation data -- not a diagnostic
          probability or medical assessment.
        </p>
      </>
    );
  }

  if (status === "stopped") {
    return (
      <p className="ml-placeholder" data-testid="ml-none-before-stop">
        Simulation ended before a prediction was produced.
      </p>
    );
  }

  return (
    <p className="ml-placeholder" data-testid="ml-warmup">
      Prediction warming up -- more simulation data is required.
    </p>
  );
}
