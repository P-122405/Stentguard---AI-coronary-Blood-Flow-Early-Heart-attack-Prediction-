/**
 * REST wrappers for the ward endpoints (backend/app/api/ward.py). Each one calls
 * exactly one route and returns the same `ApiResult` shape as the rest of the client.
 */
import { request } from "./client";
import type { ApiResult } from "./types";
import { resolveStreamUrl } from "./wsUrl";
import type { WardAcknowledgeResponse, WardNotifyDoctorResponse, WardSnapshot, WardStatus } from "./wardTypes";

export function startWard(): Promise<ApiResult<WardStatus>> {
  return request<WardStatus>("/ward/start", { method: "POST" });
}

export function stopWard(): Promise<ApiResult<WardStatus>> {
  return request<WardStatus>("/ward/stop", { method: "POST" });
}

export function getWardSnapshot(): Promise<ApiResult<WardSnapshot>> {
  return request<WardSnapshot>("/ward/snapshot");
}

export function acknowledgeWardAlarm(alarmId: string): Promise<ApiResult<WardAcknowledgeResponse>> {
  return request<WardAcknowledgeResponse>(`/ward/alarms/${encodeURIComponent(alarmId)}/acknowledge`, { method: "POST" });
}

/** Logs that a doctor was notified about an active alarm. The backend sends no message. */
export function notifyWardDoctor(alarmId: string): Promise<ApiResult<WardNotifyDoctorResponse>> {
  return request<WardNotifyDoctorResponse>(`/ward/alarms/${encodeURIComponent(alarmId)}/notify-doctor`, { method: "POST" });
}

/** The ward summary WebSocket, resolved against the configured backend like every other stream. */
export function wardStreamUrl(): string {
  return resolveStreamUrl("/ward/stream");
}
