/**
 * Resolves the WebSocket URL for the Phase 5 streaming endpoint
 * (Section 24: `WS /simulation/{id}/stream`) from whatever `ws_url`
 * `POST /simulation/start` returned (Section 26). The real backend
 * (`backend/app/api/simulation.py::_ws_url`) always returns a
 * relative path (e.g. "/simulation/{id}/stream") -- host/port/scheme
 * are a deployment concern the backend doesn't own -- but this also
 * tolerates an already-absolute `ws://`/`wss://`/`http(s)://` value
 * in case a future deployment ever returns one, so a relative path is
 * never assumed to be the only valid shape.
 *
 * `apiBaseUrl` defaults to the same `VITE_API_BASE_URL`-derived value
 * (`getApiBaseUrl()`) the rest of the REST client already uses, so a
 * relative `ws_url` resolves against the exact backend this frontend
 * is already configured to talk to -- never a hard-coded hostname.
 */
import { getApiBaseUrl } from "./client";

const ABSOLUTE_WS_SCHEME = /^wss?:\/\//i;
const ABSOLUTE_HTTP_SCHEME = /^https?:\/\//i;

export function resolveStreamUrl(wsUrl: string, apiBaseUrl: string = getApiBaseUrl()): string {
  if (ABSOLUTE_WS_SCHEME.test(wsUrl)) {
    return wsUrl;
  }

  if (ABSOLUTE_HTTP_SCHEME.test(wsUrl)) {
    const absolute = new URL(wsUrl);
    absolute.protocol = absolute.protocol === "https:" ? "wss:" : "ws:";
    return absolute.toString();
  }

  const base = new URL(apiBaseUrl);
  const resolved = new URL(wsUrl, base);
  resolved.protocol = base.protocol === "https:" ? "wss:" : "ws:";
  return resolved.toString();
}
