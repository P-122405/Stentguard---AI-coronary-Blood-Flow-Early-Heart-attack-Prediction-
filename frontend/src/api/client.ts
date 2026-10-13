/**
 * Small, reusable, typed API client for the Phase 5 FastAPI backend
 * (Section 27: "Server state ... via a cached fetch layer"). Every
 * function here wraps exactly one already-implemented backend route
 * (Section 26) -- no invented endpoint, field, or fallback response.
 *
 * The backend base URL is read once from `VITE_API_BASE_URL` (see
 * `frontend/.env.example`) rather than hard-coded per call-site
 * (Section 7 of the Step 2 brief). It defaults to the FastAPI dev
 * server's own default (`http://localhost:8000`) so a fresh checkout
 * works without any `.env` file. Cross-origin requests from the Vite
 * dev server (`http://localhost:5173`) rely entirely on Phase 6 Step
 * 1's CORS middleware -- this client deliberately does not proxy
 * through the dev server.
 */
import type {
  ApiError,
  ApiResult,
  DatasetsResponse,
  HealthResponse,
  ModelsResponse,
  SessionMetrics,
  SimulationStopResponse,
} from "./types";

const DEFAULT_BASE_URL = "http://localhost:8000";

/**
 * Chooses the API base URL from the build mode and the configured value.
 *
 * - Production build (served by the backend itself): the page's own origin,
 *   so the API is always called on the same host and port as the page.
 * - Development (`npm run dev`): `VITE_API_BASE_URL` when set, otherwise the
 *   FastAPI dev server's default, exactly as before.
 *
 * Pure, so the production and development branches can be tested directly.
 */
export function resolveApiBaseUrl(configured: string | undefined, isProduction: boolean, origin: string): string {
  if (isProduction) return origin;
  return typeof configured === "string" && configured.length > 0 ? configured : DEFAULT_BASE_URL;
}

/** Exported (not just used internally) so tests/components can display
 * or reason about which backend a given client instance targets. */
export function getApiBaseUrl(): string {
  return resolveApiBaseUrl(import.meta.env.VITE_API_BASE_URL, import.meta.env.PROD, window.location.origin);
}

function networkError(message: string): ApiError {
  return { kind: "network", message };
}

function parseError(message: string): ApiError {
  return { kind: "parse", message };
}

/**
 * The backend uses two distinct error-body shapes (both already
 * sanitized server-side -- never a stack trace or filesystem path,
 * per Step 1's `test_health.py`/`test_cors.py` coverage): Step 1's
 * `InferenceRequestError` handler returns `{"error": {"code",
 * "message"}}` (backend/app/main.py), while every plain
 * `HTTPException` (404s in `scenarios.py`/`simulation.py`) returns
 * FastAPI's own default `{"detail": "..."}`. Both are read here;
 * neither shape is invented.
 */
function extractErrorMessage(body: unknown): string | undefined {
  if (body && typeof body === "object") {
    const record = body as Record<string, unknown>;
    const errorField = record.error;
    if (errorField && typeof errorField === "object") {
      const message = (errorField as Record<string, unknown>).message;
      if (typeof message === "string") return message;
    }
    if (typeof record.detail === "string") return record.detail;
  }
  return undefined;
}

function extractErrorCode(body: unknown): string | undefined {
  if (body && typeof body === "object") {
    const errorField = (body as Record<string, unknown>).error;
    if (errorField && typeof errorField === "object") {
      const code = (errorField as Record<string, unknown>).code;
      if (typeof code === "string") return code;
    }
  }
  return undefined;
}

function httpError(status: number, body: unknown): ApiError {
  return {
    kind: "http",
    message: extractErrorMessage(body) ?? `request failed with status ${status}`,
    status,
    code: extractErrorCode(body),
  };
}

/** Exported (Core Phase 1) so `api/coreClient.ts` can reuse the exact
 * same fetch/error-handling behavior for the new patient/monitoring
 * endpoints, rather than duplicating it -- no behavior change here. */
export async function request<T>(path: string, init?: RequestInit): Promise<ApiResult<T>> {
  let response: Response;
  try {
    response = await fetch(`${getApiBaseUrl()}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    });
  } catch (cause) {
    const message = cause instanceof Error ? cause.message : "network request failed";
    return { ok: false, error: networkError(message) };
  }

  let body: unknown;
  try {
    body = response.status === 204 ? undefined : await response.json();
  } catch {
    if (response.ok) {
      return { ok: false, error: parseError("response body was not valid JSON") };
    }
    body = undefined;
  }

  if (!response.ok) {
    return { ok: false, error: httpError(response.status, body) };
  }

  return { ok: true, data: body as T };
}

/** GET /health (Section 26: "Liveness/readiness"). */
export function getHealth(): Promise<ApiResult<HealthResponse>> {
  return request<HealthResponse>("/health");
}

/** GET /ml/models (Section 26: "List available model versions + evaluation summaries"). */
export function getModels(): Promise<ApiResult<ModelsResponse>> {
  return request<ModelsResponse>("/ml/models");
}

/** GET /datasets (Section 26: "Dataset metadata (version, size, class balance)"). */
export function getDatasets(): Promise<ApiResult<DatasetsResponse>> {
  return request<DatasetsResponse>("/datasets");
}

/** POST /simulation/{session_id}/stop (Section 26: "End a session"). */
export function stopSimulation(sessionId: string): Promise<ApiResult<SimulationStopResponse>> {
  return request<SimulationStopResponse>(`/simulation/${encodeURIComponent(sessionId)}/stop`, {
    method: "POST",
  });
}

/** GET /metrics/{session_id} (Section 26: "Derived metrics summary for a session"). */
export function getMetrics(sessionId: string): Promise<ApiResult<SessionMetrics>> {
  return request<SessionMetrics>(`/metrics/${encodeURIComponent(sessionId)}`);
}
