/**
 * Minimal proof that the browser can reach the Phase 5 backend
 * (Section 11 of the Step 2 brief: "prove Browser -> Frontend API
 * client -> FastAPI -> existing Phase 5 services works end-to-end").
 * Displays backend health, served model version, and served dataset
 * version -- nothing more. This is explicitly not the final dashboard
 * (Section 28 owns that); no charts, no styling system, no polish.
 */
import { useEffect, useState } from "react";

import { getDatasets, getHealth, getModels } from "../api/client";
import type { DatasetsResponse, HealthResponse, ModelsResponse } from "../api/types";

type Loadable<T> =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "success"; data: T };

function useLoadable<T>(load: () => Promise<{ ok: boolean; data?: T; error?: { message: string } }>) {
  const [state, setState] = useState<Loadable<T>>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    load().then((result) => {
      if (cancelled) return;
      if (result.ok && result.data !== undefined) {
        setState({ status: "success", data: result.data });
      } else {
        setState({ status: "error", message: result.error?.message ?? "request failed" });
      }
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attempt]);

  /** Sends the request again; the state goes back to loading while it runs. */
  const retry = () => {
    setState({ status: "loading" });
    setAttempt((a) => a + 1);
  };

  return { ...state, retry };
}

function dotState(status: Loadable<unknown>["status"]): "is-ok" | "is-warn" | "is-error" {
  if (status === "success") return "is-ok";
  if (status === "error") return "is-error";
  return "is-warn";
}

export function StatusOverview() {
  const health = useLoadable<HealthResponse>(getHealth);
  const models = useLoadable<ModelsResponse>(getModels);
  const datasets = useLoadable<DatasetsResponse>(getDatasets);

  return (
    <section aria-label="Backend status" className="card">
      <h2 className="visually-hidden">Backend status</h2>

      <div className="backend-status-grid">
        <div data-testid="health-status">
          <span className={`chip-dot ${dotState(health.status)}`} style={{ display: "inline-block", marginRight: "0.4rem" }} />
          {health.status === "loading" && <span className="status-row-value">Checking backend health...</span>}
          {health.status === "error" && (
            <span className="status-row-value state-message" role="alert">
              <span>Backend unreachable: {health.message}</span>
              <button type="button" className="btn" onClick={health.retry} data-testid="health-retry">
                Retry
              </button>
            </span>
          )}
          {health.status === "success" && (
            <span className="status-row-value">
              Backend {health.data.status === "ok" ? "online" : health.data.status}, model {health.data.model_service_loaded ? "loaded" : "not loaded"}
            </span>
          )}
          {health.status === "success" && !health.data.model_service_loaded && (
            <span className="status-row-value state-message" role="alert" data-testid="model-not-loaded">
              <span>Model not loaded. Monitoring cannot run until the model is available.</span>
              {health.data.model_error && <span className="status-row-detail">Reason: {health.data.model_error}</span>}
              <button type="button" className="btn" onClick={health.retry} data-testid="health-retry">
                Retry
              </button>
            </span>
          )}
        </div>

        <div data-testid="model-status">
          <div className="status-row-label">Model</div>
          {models.status === "loading" && <div className="status-row-value">Loading model info...</div>}
          {models.status === "error" && (
            <div className="status-row-value state-message" role="alert">
              <span>Could not load model info: {models.message}</span>
              <button type="button" className="btn" onClick={models.retry} data-testid="models-retry">
                Retry
              </button>
            </div>
          )}
          {models.status === "success" &&
            (models.data.models.length > 0 ? (
              <div className="status-row-value">
                {models.data.models[0].model_version} ({models.data.models[0].model_type})
              </div>
            ) : (
              <div className="status-row-value">No model currently served.</div>
            ))}
        </div>

        <div data-testid="dataset-status">
          <div className="status-row-label">Dataset</div>
          {datasets.status === "loading" && <div className="status-row-value">Loading dataset info...</div>}
          {datasets.status === "error" && (
            <div className="status-row-value state-message" role="alert">
              <span>Could not load dataset info: {datasets.message}</span>
              <button type="button" className="btn" onClick={datasets.retry} data-testid="datasets-retry">
                Retry
              </button>
            </div>
          )}
          {datasets.status === "success" &&
            (datasets.data.datasets.length > 0 ? (
              <div className="status-row-value">{datasets.data.datasets[0].dataset_version}</div>
            ) : (
              <div className="status-row-value">No dataset metadata available.</div>
            ))}
        </div>
      </div>
    </section>
  );
}
