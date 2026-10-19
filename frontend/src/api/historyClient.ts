/**
 * REST wrapper for the patient detail history (backend/app/api/simulation.py,
 * `GET /simulation/{id}/history`). One call, the same `ApiResult` shape as the rest of the client.
 */
import { request } from "./client";
import type { ApiResult } from "./types";
import type { SimulationHistoryResponse } from "./historyTypes";

/** The last `windowS` seconds of a session's history, thinned to at most `maxPoints` for plotting. */
export function getSimulationHistory(
  sessionId: string,
  windowS: number = 1800,
  maxPoints: number = 1200
): Promise<ApiResult<SimulationHistoryResponse>> {
  const query = `?window_s=${windowS}&max_points=${maxPoints}`;
  return request<SimulationHistoryResponse>(`/simulation/${encodeURIComponent(sessionId)}/history${query}`);
}
