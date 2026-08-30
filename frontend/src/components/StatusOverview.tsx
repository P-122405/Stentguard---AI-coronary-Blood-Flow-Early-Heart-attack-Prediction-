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
  }, []);

  return state;
}

export function StatusOverview() {
  const health = useLoadable<HealthResponse>(getHealth);
  const models = useLoadable<ModelsResponse>(getModels);
  const datasets = useLoadable<DatasetsResponse>(getDatasets);

  return (
    <section aria-label="Backend status">
      <h2>Backend status</h2>

      <div data-testid="health-status">
        {health.status === "loading" && <p>Checking backend health...</p>}
        {health.status === "error" && <p role="alert">Backend unreachable: {health.message}</p>}
        {health.status === "success" && (
          <p>
            Status: {health.data.status} (model loaded: {String(health.data.model_service_loaded)})
          </p>
        )}
      </div>

      <div data-testid="model-status">
        {models.status === "loading" && <p>Loading model info...</p>}
        {models.status === "error" && <p role="alert">Could not load model info: {models.message}</p>}
        {models.status === "success" &&
          (models.data.models.length > 0 ? (
            <p>
              Model: {models.data.models[0].model_version} ({models.data.models[0].model_type})
            </p>
          ) : (
            <p>No model currently served.</p>
          ))}
      </div>

      <div data-testid="dataset-status">
        {datasets.status === "loading" && <p>Loading dataset info...</p>}
        {datasets.status === "error" && (
          <p role="alert">Could not load dataset info: {datasets.message}</p>
        )}
        {datasets.status === "success" &&
          (datasets.data.datasets.length > 0 ? (
            <p>Dataset: {datasets.data.datasets[0].dataset_version}</p>
          ) : (
            <p>No dataset metadata available.</p>
          ))}
      </div>
    </section>
  );
}
