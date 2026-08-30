/**
 * Phase 6 Step 6: accumulates the real `StreamFrame` history for the
 * current session (Section 28: "Flow/pressure over time -- live-
 * appending line charts, proximal vs. distal traces") and fetches the
 * already-computed session metrics summary (Section 26:
 * `GET /metrics/{session_id}`) exactly once per session -- never
 * recomputed here, never re-fetched per frame.
 *
 * Session identity is tracked by `sessionId`: history/metrics are
 * cleared only when a genuinely NEW, distinct session id appears.
 * `sessionId` going back to `null` -- which `useSimulation()` (Step 4)
 * already does on stop, natural completion, or error -- does NOT
 * clear anything here, so "stopped/completed: retain the completed
 * session's chart history" falls out for free rather than needing
 * special-case code. Likewise, pausing never fabricates a point: this
 * hook only appends when `latestFrame`'s reference actually changes,
 * and the backend simply stops pushing frames while paused (Step 3),
 * so there is nothing to append during a pause -- no separate
 * "paused" branch is needed here either.
 *
 * Bounded memory (Section 37: "Rolling, bounded history buffer -- no
 * unbounded growth in a long-running session"): `history` is capped
 * at `MAX_HISTORY_POINTS`; once exceeded, the oldest points are
 * dropped first (a sliding window), never the newest.
 */
import { useEffect, useRef, useState } from "react";

import { getMetrics } from "../api/client";
import type { SessionMetrics, StreamFrame } from "../api/types";

/** ~24s of history at the backend's own ~20-30Hz emit rate (Section
 * 23/37), comfortably covering every current scenario's full 10s
 * `duration_s` with headroom, while still bounding memory for a
 * hypothetical longer-running scenario. */
export const MAX_HISTORY_POINTS = 600;

export interface UseMetricsHistoryResult {
  /** Every validated `StreamFrame` received this session, oldest first, capped at `MAX_HISTORY_POINTS`. */
  history: StreamFrame[];
  /** The session's `GET /metrics/{session_id}` response, or `null` before it resolves / when unavailable. */
  metrics: SessionMetrics | null;
  /** User-safe error message from the metrics fetch, or `null`. */
  metricsError: string | null;
}

export function useMetricsHistory(
  sessionId: string | null,
  latestFrame: StreamFrame | null
): UseMetricsHistoryResult {
  const [history, setHistory] = useState<StreamFrame[]>([]);
  const [metrics, setMetrics] = useState<SessionMetrics | null>(null);
  const [metricsError, setMetricsError] = useState<string | null>(null);
  const activeSessionRef = useRef<string | null>(null);

  useEffect(() => {
    if (!sessionId || sessionId === activeSessionRef.current) return;
    activeSessionRef.current = sessionId;
    setHistory([]);
    setMetrics(null);
    setMetricsError(null);

    let cancelled = false;
    getMetrics(sessionId).then((result) => {
      if (cancelled) return;
      if (result.ok) {
        setMetrics(result.data);
      } else {
        setMetricsError(result.error.message);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  useEffect(() => {
    if (!latestFrame) return;
    setHistory((prev) => {
      const next = prev.length >= MAX_HISTORY_POINTS ? prev.slice(prev.length - MAX_HISTORY_POINTS + 1) : prev.slice();
      next.push(latestFrame);
      return next;
    });
  }, [latestFrame]);

  return { history, metrics, metricsError };
}
