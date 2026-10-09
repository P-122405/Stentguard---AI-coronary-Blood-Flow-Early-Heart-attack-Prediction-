/**
 * Core Phase 1: typed client for the new patient/procedure/vessel/
 * monitoring-session backend endpoints. Reuses `api/client.ts`'s own
 * `request<T>()` (exported for exactly this reason) and
 * `getApiBaseUrl()` -- same `ApiResult<T>` wrapper, same base-URL
 * resolution, same error-shape handling as every MVP client function.
 * No new fetch/error-handling logic is introduced here.
 *
 * Every function wraps exactly one already-implemented Core Phase 1
 * backend route (`backend/app/api/{patients,procedures,vessels,
 * monitoring}.py`) -- no invented endpoint or fallback response.
 */
import { request } from "./client";
import type { ApiResult } from "./types";
import type {
  EventListResponse,
  Lesion,
  LesionCreateRequest,
  Measurement,
  MeasurementListResponse,
  MonitoringSession,
  MonitoringSessionCreateRequest,
  MonitoringSessionListResponse,
  Patient,
  PatientCreateRequest,
  PatientListResponse,
  PatientOverviewEntry,
  PatientOverviewResponse,
  Prediction,
  PredictionListResponse,
  Procedure,
  ProcedureCreateRequest,
  ProcedureListResponse,
  SimulationClinicalContext,
  Stent,
  StentCreateRequest,
  Vessel,
  VesselCreateRequest,
  VesselListResponse,
  VesselState,
} from "./coreTypes";

// -- patients -----------------------------------------------------------------

export function createPatient(body: PatientCreateRequest): Promise<ApiResult<Patient>> {
  return request<Patient>("/patients", { method: "POST", body: JSON.stringify(body) });
}

export function listPatients(): Promise<ApiResult<PatientListResponse>> {
  return request<PatientListResponse>("/patients");
}

export function getPatient(patientId: string): Promise<ApiResult<Patient>> {
  return request<Patient>(`/patients/${encodeURIComponent(patientId)}`);
}

// -- procedures ---------------------------------------------------------------

export function createProcedure(body: ProcedureCreateRequest): Promise<ApiResult<Procedure>> {
  return request<Procedure>("/procedures", { method: "POST", body: JSON.stringify(body) });
}

export function getProcedure(procedureId: string): Promise<ApiResult<Procedure>> {
  return request<Procedure>(`/procedures/${encodeURIComponent(procedureId)}`);
}

export function listProceduresForPatient(patientId: string): Promise<ApiResult<ProcedureListResponse>> {
  return request<ProcedureListResponse>(`/patients/${encodeURIComponent(patientId)}/procedures`);
}

/** Core Phase 2H, Requirement 2 ("a Procedure must identify its
 * Vessel"). */
export function listVesselsForProcedure(procedureId: string): Promise<ApiResult<VesselListResponse>> {
  return request<VesselListResponse>(`/procedures/${encodeURIComponent(procedureId)}/vessels`);
}

// -- vessels --------------------------------------------------------------

export function createVessel(body: VesselCreateRequest): Promise<ApiResult<Vessel>> {
  return request<Vessel>("/vessels", { method: "POST", body: JSON.stringify(body) });
}

export function getVessel(vesselId: string): Promise<ApiResult<Vessel>> {
  return request<Vessel>(`/vessels/${encodeURIComponent(vesselId)}`);
}

export function getVesselState(vesselId: string): Promise<ApiResult<VesselState>> {
  return request<VesselState>(`/vessels/${encodeURIComponent(vesselId)}/state`);
}

export function createLesion(vesselId: string, body: LesionCreateRequest): Promise<ApiResult<Lesion>> {
  return request<Lesion>(`/vessels/${encodeURIComponent(vesselId)}/lesions`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function createStent(vesselId: string, body: StentCreateRequest): Promise<ApiResult<Stent>> {
  return request<Stent>(`/vessels/${encodeURIComponent(vesselId)}/stents`, {
    method: "POST",
    body: JSON.stringify(body),
  });
}

// -- monitoring sessions --------------------------------------------------------

export function createMonitoringSession(
  body: MonitoringSessionCreateRequest
): Promise<ApiResult<MonitoringSession>> {
  return request<MonitoringSession>("/monitoring/sessions", { method: "POST", body: JSON.stringify(body) });
}

export function getMonitoringSession(sessionId: string): Promise<ApiResult<MonitoringSession>> {
  return request<MonitoringSession>(`/monitoring/sessions/${encodeURIComponent(sessionId)}`);
}

export function listMonitoringSessionsForPatient(patientId: string): Promise<ApiResult<MonitoringSessionListResponse>> {
  return request<MonitoringSessionListResponse>(`/patients/${encodeURIComponent(patientId)}/monitoring-sessions`);
}

export function startMonitoringSession(sessionId: string): Promise<ApiResult<MonitoringSession>> {
  return request<MonitoringSession>(`/monitoring/sessions/${encodeURIComponent(sessionId)}/start`, {
    method: "POST",
  });
}

export function stopMonitoringSession(sessionId: string): Promise<ApiResult<MonitoringSession>> {
  return request<MonitoringSession>(`/monitoring/sessions/${encodeURIComponent(sessionId)}/stop`, {
    method: "POST",
  });
}

/** Core Phase 2H, Requirement 7 ("which patient/procedure/vessel does
 * this live simulation belong to") -- the reverse lookup, by
 * simulation_session_id, of the forward link `startMonitoringSession`
 * establishes. */
export function getSimulationClinicalContext(
  simulationSessionId: string
): Promise<ApiResult<SimulationClinicalContext>> {
  return request<SimulationClinicalContext>(
    `/monitoring/sessions/by-simulation/${encodeURIComponent(simulationSessionId)}`
  );
}

/** Monitoring redesign: the patient list the dashboard starts from. */
export function getPatientOverview(): Promise<ApiResult<PatientOverviewResponse>> {
  return request<PatientOverviewResponse>("/monitoring/patient-overview");
}

// -- session sub-resources (read-only in Phase 1) --------------------------------

export function getSessionMeasurements(sessionId: string): Promise<ApiResult<MeasurementListResponse>> {
  return request<MeasurementListResponse>(`/monitoring/sessions/${encodeURIComponent(sessionId)}/measurements`);
}

export function getRecentSessionMeasurements(
  sessionId: string,
  limit = 50
): Promise<ApiResult<MeasurementListResponse>> {
  return request<MeasurementListResponse>(
    `/monitoring/sessions/${encodeURIComponent(sessionId)}/measurements/recent?limit=${encodeURIComponent(String(limit))}`
  );
}

export function getSessionPredictions(sessionId: string): Promise<ApiResult<PredictionListResponse>> {
  return request<PredictionListResponse>(`/monitoring/sessions/${encodeURIComponent(sessionId)}/predictions`);
}

export function getSessionEvents(sessionId: string): Promise<ApiResult<EventListResponse>> {
  return request<EventListResponse>(`/monitoring/sessions/${encodeURIComponent(sessionId)}/events`);
}

export type {
  Lesion,
  Measurement,
  MonitoringSession,
  Patient,
  PatientOverviewEntry,
  Prediction,
  Procedure,
  SimulationClinicalContext,
  Stent,
  Vessel,
  VesselState,
};
