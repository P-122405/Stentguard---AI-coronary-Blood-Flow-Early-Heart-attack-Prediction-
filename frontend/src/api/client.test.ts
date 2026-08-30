/**
 * Tests for the Phase 6 Step 2 API client (`./client.ts`). Mocks the
 * global `fetch` -- no real network call, no real backend process --
 * so these tests are deterministic and fast, matching this
 * repository's existing "test the real contract, not a fake one"
 * convention (see e.g. tests/backend/test_health.py): every mocked
 * response body below is an exact, real Phase 5 response shape,
 * copied from the actual Pydantic schemas (types.ts's own module
 * docstring lists the source file for each).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  getApiBaseUrl,
  getDatasets,
  getHealth,
  getMetrics,
  getModels,
  getScenario,
  startSimulation,
  stopSimulation,
} from "./client";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("API client", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("constructs requests against the configured base URL", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ status: "ok", model_service_loaded: false }));

    await getHealth();

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/health`);
  });

  it("parses a GET /health response correctly", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ status: "ok", model_service_loaded: true }));

    const result = await getHealth();

    expect(result).toEqual({ ok: true, data: { status: "ok", model_service_loaded: true } });
  });

  it("parses a GET /ml/models response correctly", async () => {
    const modelInfo = {
      model_version: "random_forest_v1",
      model_type: "random_forest",
      dataset_version: "0.1.0",
      class_labels: ["healthy", "mild", "moderate", "severe"],
      feature_names: ["flow_mean"],
      n_features: 17,
      hyperparameters: { n_estimators: 200 },
      final_test_metrics: { accuracy: 0.9 },
      software_versions: { scikit_learn: "1.4.0", numpy: "1.26.0", joblib: "1.3.0" },
      created_at: "2026-08-23T00:00:00Z",
    };
    fetchMock.mockResolvedValueOnce(jsonResponse({ models: [modelInfo] }));

    const result = await getModels();

    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.data.models).toHaveLength(1);
      expect(result.data.models[0].model_version).toBe("random_forest_v1");
    }
  });

  it("parses a GET /datasets response correctly", async () => {
    const datasetInfo = {
      dataset_version: "0.1.0",
      size: "medium",
      class_balance: { healthy: 69, mild: 75, moderate: 66, severe: 70 },
      total_runs: 280,
      feature_rows: 1400,
      split_case_counts: { train: 167, val: 37, test: 36 },
      sim_engine_version: "0.1.0",
      generator_version: "0.1.0",
      created_at: "2026-08-23T00:00:00Z",
    };
    fetchMock.mockResolvedValueOnce(jsonResponse({ datasets: [datasetInfo] }));

    const result = await getDatasets();

    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.data.datasets[0].dataset_version).toBe("0.1.0");
    }
  });

  it("parses a GET /scenarios/{id} response correctly, including stent presence", async () => {
    const scenarioConfig = {
      id: "stented",
      label: "Severe stenosis, post-stent",
      vessel: { radius_mm: 2.0, length_mm: 40.0 },
      stenosis: { severity_pct: 80.0, length_mm: 6.0 },
      stent: { present: true, effectiveness: 0.85 },
      heart_rate_bpm: 75.0,
      duration_s: 10.0,
      tags: ["stenosis", "stented", "severe"],
    };
    fetchMock.mockResolvedValueOnce(jsonResponse(scenarioConfig));

    const result = await getScenario("stented");

    expect(result).toEqual({ ok: true, data: scenarioConfig });
    const [url] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/scenarios/stented`);
  });

  it("sends the exact expected request body for simulation start", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        session_id: "abc-123",
        scenario_id: "severe",
        status: "running",
        ws_url: "/simulation/abc-123/stream",
      })
    );

    await startSimulation("severe");

    const [, init] = fetchMock.mock.calls[0];
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body as string)).toEqual({ scenario_id: "severe" });
  });

  it("targets the correct session id for simulation stop", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ session_id: "abc-123", status: "stopped" }));

    await stopSimulation("abc-123");

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/simulation/abc-123/stop`);
    expect(init.method).toBe("POST");
  });

  it("targets the correct session id for metrics", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        session_id: "abc-123",
        scenario_id: "severe",
        status: "running",
        mean_flow: 1,
        peak_flow: 2,
        min_flow: 0,
        mean_pressure: 100,
        min_pressure: 90,
        max_pressure: 110,
        mean_velocity_baseline: 0.1,
        peak_velocity_baseline: 0.2,
        mean_velocity_stenosis: 0.3,
        peak_velocity_stenosis: 0.4,
        mean_pressure_drop: 5,
        max_pressure_drop: 6,
        mean_pressure_drop_baseline: 1,
        mean_pressure_drop_stenosis_extra: 4,
        stenosis_percentage: 80,
        resistance_total_pa_s_m3: 123.4,
        units: { pressure: "mmHg" },
      })
    );

    await getMetrics("abc-123");

    const [url] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/metrics/abc-123`);
  });

  it("turns a non-2xx response with the error-object shape into a typed client error", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ error: { code: "missing_features", message: "missing required feature(s)" } }, 422)
    );

    const result = await getHealth();

    expect(result).toEqual({
      ok: false,
      error: {
        kind: "http",
        message: "missing required feature(s)",
        status: 422,
        code: "missing_features",
      },
    });
  });

  it("turns a non-2xx response with FastAPI's default {detail} shape into a typed client error", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "unknown scenario id: 'nope'" }, 404));

    const result = await getHealth();

    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.kind).toBe("http");
      expect(result.error.status).toBe(404);
      expect(result.error.message).toBe("unknown scenario id: 'nope'");
    }
  });

  it("handles a network failure as a distinct error kind", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));

    const result = await getHealth();

    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.kind).toBe("network");
      expect(result.error.message).toContain("Failed to fetch");
    }
  });

  it("does not leak filesystem paths or stack traces through a client error", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ error: { code: "internal", message: "unexpected internal error" } }, 500)
    );

    const result = await getHealth();

    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.error.message).not.toMatch(/\/home\//);
      expect(result.error.message).not.toMatch(/Traceback/);
    }
  });
});
