/**
 * Subscribes to the ward summary stream (`WS /ward/stream`). The server sends a
 * snapshot whenever the ward changes (about 4 Hz while it runs), and the view just
 * renders the latest one. Connection loss shows as "closed" and reconnects after a
 * fixed delay until the page unmounts. Malformed frames are dropped, never rendered.
 */
import { useEffect, useState } from "react";

import { wardStreamUrl } from "../api/wardClient";
import type { WardSnapshot } from "../api/wardTypes";

export type WardConnection = "connecting" | "open" | "closed";

export const WARD_RECONNECT_MS = 2000;

/** Returns the snapshot when the frame has the expected shape, otherwise null. */
export function parseWardSnapshot(data: unknown): WardSnapshot | null {
  if (typeof data !== "string") return null;
  try {
    const value: unknown = JSON.parse(data);
    if (value && typeof value === "object") {
      const record = value as Record<string, unknown>;
      if (typeof record.running === "boolean" && Array.isArray(record.patients) && Array.isArray(record.alarms)) {
        return value as WardSnapshot;
      }
    }
  } catch {
    // Not JSON: dropped below.
  }
  return null;
}

/**
 * `enabled: false` opens no socket. The app opens one ward stream and passes it down, so the
 * ward view and the patient detail view share it rather than each opening their own.
 */
export function useWardStream(options: { enabled?: boolean } = {}): { snapshot: WardSnapshot | null; connection: WardConnection } {
  const enabled = options.enabled ?? true;
  const [snapshot, setSnapshot] = useState<WardSnapshot | null>(null);
  const [connection, setConnection] = useState<WardConnection>("connecting");

  useEffect(() => {
    let socket: WebSocket | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let cancelled = false;

    const scheduleRetry = () => {
      if (cancelled) return;
      setConnection("closed");
      retryTimer = setTimeout(connect, WARD_RECONNECT_MS);
    };

    function connect() {
      retryTimer = null;
      if (cancelled) return;
      setConnection("connecting");
      try {
        socket = new WebSocket(wardStreamUrl());
      } catch {
        scheduleRetry();
        return;
      }
      socket.onopen = () => setConnection("open");
      socket.onmessage = (event: MessageEvent) => {
        const next = parseWardSnapshot(event.data);
        if (next !== null) setSnapshot(next);
      };
      // A failed connection fires close as well, so one retry path covers both.
      socket.onclose = () => scheduleRetry();
    }

    if (!enabled) return;
    connect();
    return () => {
      cancelled = true;
      if (retryTimer !== null) clearTimeout(retryTimer);
      // A socket still connecting is closed once it opens: closing it early makes the browser log a warning.
      if (socket !== null && socket.readyState === WebSocket.CONNECTING) {
        socket.onopen = () => socket?.close();
      } else {
        socket?.close();
      }
    };
  }, [enabled]);

  return { snapshot, connection };
}
