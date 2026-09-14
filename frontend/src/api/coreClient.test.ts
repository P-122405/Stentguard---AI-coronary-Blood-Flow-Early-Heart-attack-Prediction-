/**
 * Tests for the Core Phase 1 API client (`./coreClient.ts`). Same
 * mocked-`fetch` convention `client.test.ts` already establishes --
 * every mocked response body below is a real backend response shape,
 * copied from `backend/app/schemas/{patient,procedure,vessel,
 * monitoring}.py`.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { getApiBaseUrl } from "./client";
import {
  createLesion,
  createMonitoringSession,
  createPatient,
  createProcedure,
  createStent,
  createVessel,
  getMonitoringSession,
  getPatient,
  getProcedure,
  getRecentSessionMeasurements,
  getSessionEvents,
  getSessionMeasurements,
  getSessionPredictions,
  getSimulationClinicalContext,
  getVessel,
  getVesselState,
  listMonitoringSessionsForPatient,
  listPatients,
  listProceduresForPatient,
  listVesselsForProcedure,
  startMonitoringSession,
  stopMonitoringSession,
} from "./coreClient";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const PATIENT = {
  patient_id: "p1",
  label: "Demo",
  age_years: null,
  sex: null,
  notes: null,
  created_at: "t",
  updated_at: "t",
};

describe("Core API client", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("createPatient POSTs to /patients with the request body", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(PATIENT));
    const result = await createPatient({ label: "Demo" });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/patients`);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ label: "Demo" });
    expect(result).toEqual({ ok: true, data: PATIENT });
  });

  it("listPatients GETs /patients", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ patients: [PATIENT] }));
    const result = await listPatients();
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/patients`);
    expect(result).toEqual({ ok: true, data: { patients: [PATIENT] } });
  });

  it("getPatient GETs /patients/{id}, URL-encoded", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(PATIENT));
    await getPatient("p 1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/patients/p%201`);
  });

  it("createProcedure POSTs to /procedures", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await createProcedure({
      patient_id: "p1",
      procedure_type: "diagnostic_angiography",
      performed_at: "t",
      target_vessel: "LAD",
    });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/procedures`);
    expect(init.method).toBe("POST");
  });

  it("getProcedure GETs /procedures/{id}", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await getProcedure("proc1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/procedures/proc1`);
  });

  it("listProceduresForPatient GETs /patients/{id}/procedures", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ procedures: [] }));
    await listProceduresForPatient("p1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/patients/p1/procedures`);
  });

  it("createVessel POSTs to /vessels", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await createVessel({ patient_id: "p1", name: "LAD", baseline_radius_mm: 2.0, baseline_length_mm: 40.0 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/vessels`);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({
      patient_id: "p1",
      name: "LAD",
      baseline_radius_mm: 2.0,
      baseline_length_mm: 40.0,
    });
  });

  it("createLesion POSTs to /vessels/{id}/lesions", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await createLesion("v1", { severity_pct: 80.0, length_mm: 6.0 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/vessels/v1/lesions`);
    expect(init.method).toBe("POST");
  });

  it("createStent POSTs to /vessels/{id}/stents", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await createStent("v1", { effectiveness: 0.85 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/vessels/v1/stents`);
    expect(init.method).toBe("POST");
  });

  it("listVesselsForProcedure GETs /procedures/{id}/vessels", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ vessels: [] }));
    await listVesselsForProcedure("proc1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/procedures/proc1/vessels`);
  });

  it("getVessel GETs /vessels/{id}", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await getVessel("v1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/vessels/v1`);
  });

  it("getVesselState GETs /vessels/{id}/state", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await getVesselState("v1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/vessels/v1/state`);
  });

  it("createMonitoringSession POSTs to /monitoring/sessions", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await createMonitoringSession({ patient_id: "p1" });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/monitoring/sessions`);
    expect(init.method).toBe("POST");
  });

  it("getMonitoringSession GETs /monitoring/sessions/{id}", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await getMonitoringSession("s1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/monitoring/sessions/s1`);
  });

  it("listMonitoringSessionsForPatient GETs /patients/{id}/monitoring-sessions", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ sessions: [] }));
    await listMonitoringSessionsForPatient("p1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/patients/p1/monitoring-sessions`);
  });

  it("startMonitoringSession POSTs to /monitoring/sessions/{id}/start", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await startMonitoringSession("s1");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/monitoring/sessions/s1/start`);
    expect(init.method).toBe("POST");
  });

  it("stopMonitoringSession POSTs to /monitoring/sessions/{id}/stop", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({}));
    await stopMonitoringSession("s1");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe(`${getApiBaseUrl()}/monitoring/sessions/s1/stop`);
    expect(init.method).toBe("POST");
  });

  it("getSimulationClinicalContext GETs /monitoring/sessions/by-simulation/{id}", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({
        monitoring_session_id: "mon1",
        patient_id: "p1",
        procedure_id: null,
        scenario_id: "severe",
        monitoring_status: "running",
        simulation_session_id: "sim1",
        simulation_session_live: true,
      })
    );
    const result = await getSimulationClinicalContext("sim1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/monitoring/sessions/by-simulation/sim1`);
    expect(result.ok && result.data.simulation_session_live).toBe(true);
  });

  it("getSessionMeasurements GETs /monitoring/sessions/{id}/measurements", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ measurements: [] }));
    await getSessionMeasurements("s1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/monitoring/sessions/s1/measurements`);
  });

  it("getRecentSessionMeasurements GETs the /recent path with a limit query param", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ measurements: [] }));
    await getRecentSessionMeasurements("s1", 10);
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/monitoring/sessions/s1/measurements/recent?limit=10`);
  });

  it("getRecentSessionMeasurements defaults limit to 50", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ measurements: [] }));
    await getRecentSessionMeasurements("s1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/monitoring/sessions/s1/measurements/recent?limit=50`);
  });

  it("getSessionPredictions GETs /monitoring/sessions/{id}/predictions", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ predictions: [] }));
    await getSessionPredictions("s1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/monitoring/sessions/s1/predictions`);
  });

  it("getSessionEvents GETs /monitoring/sessions/{id}/events", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ events: [] }));
    await getSessionEvents("s1");
    expect(fetchMock.mock.calls[0][0]).toBe(`${getApiBaseUrl()}/monitoring/sessions/s1/events`);
  });

  it("propagates a network error as ApiError kind 'network'", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const result = await getPatient("p1");
    expect(result).toEqual({ ok: false, error: { kind: "network", message: "Failed to fetch" } });
  });

  it("propagates a non-2xx response as ApiError kind 'http'", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ detail: "unknown patient id: 'p1'" }, 404));
    const result = await getPatient("p1");
    expect(result).toEqual({
      ok: false,
      error: { kind: "http", message: "unknown patient id: 'p1'", status: 404, code: undefined },
    });
  });
});
