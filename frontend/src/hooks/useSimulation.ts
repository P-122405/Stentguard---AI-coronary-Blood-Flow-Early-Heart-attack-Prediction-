/**
 * Phase 6 Step 4: the simulation-facing state/control foundation
 * Section 27 calls "streaming state via a dedicated WebSocket hook
 * feeding a small local store". Step 3 built the dedicated WebSocket
 * hook (`useSimulationStream`); this hook is that "small local
 * store" -- it composes Step 3's stream hook with the REST
 * start/stop calls (`api/client.ts`) into one unified session state
 * machine, so a consuming UI component never needs to know about
 * `ws_url` resolution, WebSocket lifecycle events, or the
 * `StreamControlMessage` wire format.
 *
 * Section 33/34 list "Zustand for streaming state" as the intended
 * frontend stack -- explicitly flagged there as "nothing below is
 * installed yet" (i.e. aspirational, not yet a binding decision). As
 * built, Steps 2-3 already established the precedent of plain React
 * state/hooks for exactly this kind of state (no state-management
 * library added), and the state this hook owns is small enough (one
 * active session at a time, a handful of fields) that a global store
 * buys nothing here: any number of sibling components (Step 5's
 * Canvas, Step 6's charts, Step 7's ML panel) can share it by calling
 * this hook once in a common ancestor and passing the result down, or
 * by each mounting it if only one of them is ever live at a time. If
 * a genuine cross-tree sharing need appears once those steps exist,
 * that is the point to revisit Zustand -- not before.
 *
 * State machine (smallest one that matches the real backend/WS
 * behavior -- see `backend.app.schemas.simulation.SessionStatus`'s
 * own docstring: pause/resume is stream-runtime-only and never
 * widens the REST-visible session lifecycle):
 *
 *   idle --start()--> starting --(REST ok)--> connecting --(WS open)--> running
 *   running <--pause()/resume()--> paused
 *   {running,paused,connecting} --stop()--> stopping --(REST ok)--> stopped
 *   {connecting,running,paused} --(WS closes normally / already-stopped)--> stopped
 *   {connecting,running,paused} --(WS closes abnormally / unknown session)--> error
 *   starting --(REST fails)--> error
 *   stopping --(REST fails)--> error
 *   {stopped,error} --start()--> starting  (starting a new session is always allowed)
 *
 * "stopped" deliberately covers both "the user stopped it" and "the
 * trajectory finished on its own" -- the backend does not distinguish
 * these on the wire (both end in `SessionStatus.STOPPED` and a normal
 * WS close), so inventing a separate "completed" status here would
 * not be backed by anything the backend actually reports.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import { startSimulation, stopSimulation } from "../api/client";
import type { StreamFrame } from "../api/types";
import { useSimulationStream } from "./useSimulationStream";

export type SimulationStatus =
  | "idle"
  | "starting"
  | "connecting"
  | "running"
  | "paused"
  | "stopping"
  | "stopped"
  | "error";

export interface UseSimulationResult {
  status: SimulationStatus;
  /** Opaque identifier of the active session, or `null` when none is active. Never used to build a filesystem path. */
  sessionId: string | null;
  scenarioId: string | null;
  /** Most recently received, validated stream frame. Never fabricated -- `null` until the real backend sends one. */
  latestFrame: StreamFrame | null;
  /** User-safe error message, or `null`. Never a stack trace or filesystem path. */
  error: string | null;
  /** Begins a new session for `scenarioId`. Ignored (no-op) if a session is already active. */
  start: (scenarioId: string) => void;
  /** Sprint fix (clinical/simulation integration): attaches to an
   * ALREADY-STARTED session -- e.g. the simulation_session_id/ws_url a
   * `POST /monitoring/sessions/{id}/start` response now carries (see
   * `backend/app/api/monitoring.py`). Skips `POST /simulation/start`
   * entirely (that REST call already happened, server-side, as part of
   * starting the monitoring session) and reuses the exact same
   * connecting/running/pause/stop machinery `start()` uses from that
   * point on. Ignored (no-op) if a session is already active. */
  startExisting: (sessionId: string, scenarioId: string, wsUrl: string) => void;
  /** Sends the WS "pause" control. Ignored if not currently running. */
  pause: () => void;
  /** Sends the WS "resume" control. Ignored if not currently paused. */
  resume: () => void;
  /** Ends the active session via REST and disconnects the stream. Ignored if no session is active or a stop is already in flight. */
  stop: () => void;
}

export function useSimulation(): UseSimulationResult {
  const [status, setStatus] = useState<SimulationStatus>("idle");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [scenarioId, setScenarioId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const stream = useSimulationStream();

  // Guards against re-entrant/duplicate start() or stop() calls made
  // synchronously (before React has re-rendered with the new status) --
  // `status` alone isn't reliable for that within the same tick.
  const sessionActiveRef = useRef(false);
  const stoppingRef = useRef(false);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // connecting -> running, once the socket actually opens.
  useEffect(() => {
    if (stream.connectionState === "open") {
      setStatus((prev) => (prev === "connecting" ? "running" : prev));
    }
  }, [stream.connectionState]);

  // running <-> paused, mirroring Step 3's own pause bookkeeping
  // rather than tracking a second, competing copy of it here.
  useEffect(() => {
    setStatus((prev) => {
      if (prev !== "running" && prev !== "paused") return prev;
      return stream.isPaused ? "paused" : "running";
    });
  }, [stream.isPaused]);

  // The stream ending for any reason this hook did not itself
  // initiate (natural completion, 4404/4409, an abnormal close, or a
  // synchronous WebSocket-construction failure that never reaches
  // Step 3's onclose at all) -- `sessionActiveRef` is cleared first by
  // this hook's own stop() before it calls stream.disconnect(), so
  // this effect only ever fires for closes it didn't already handle.
  useEffect(() => {
    if (stream.connectionState !== "closed") return;
    if (!sessionActiveRef.current) return;
    sessionActiveRef.current = false;

    if (stream.closeInfo) {
      const { reason, message } = stream.closeInfo;
      if (reason === "abnormal" || reason === "session_not_found") {
        setError(message);
        setStatus("error");
      } else {
        setStatus("stopped");
      }
    } else {
      setError(stream.error ?? "The simulation stream closed unexpectedly.");
      setStatus("error");
    }
    setSessionId(null);
    setScenarioId(null);
  }, [stream.connectionState, stream.closeInfo, stream.error]);

  const start = useCallback(
    (newScenarioId: string) => {
      if (sessionActiveRef.current) return; // a session is already starting/active
      sessionActiveRef.current = true;
      setError(null);
      setStatus("starting");

      startSimulation(newScenarioId).then((result) => {
        if (!mountedRef.current) return;
        if (result.ok) {
          setSessionId(result.data.session_id);
          setScenarioId(result.data.scenario_id);
          setStatus("connecting");
          stream.connect(result.data.ws_url);
        } else {
          sessionActiveRef.current = false;
          setError(result.error.message);
          setStatus("error");
        }
      });
    },
    [stream]
  );

  const startExisting = useCallback(
    (newSessionId: string, newScenarioId: string, wsUrl: string) => {
      if (sessionActiveRef.current) return; // a session is already starting/active
      sessionActiveRef.current = true;
      setError(null);
      setSessionId(newSessionId);
      setScenarioId(newScenarioId);
      setStatus("connecting");
      stream.connect(wsUrl);
    },
    [stream]
  );

  const pause = useCallback(() => {
    if (!stream.isStreaming || stream.isPaused) return;
    stream.pause();
  }, [stream]);

  const resume = useCallback(() => {
    if (!stream.isStreaming || !stream.isPaused) return;
    stream.resume();
  }, [stream]);

  const stop = useCallback(() => {
    if (!sessionActiveRef.current || stoppingRef.current) return;
    const activeSessionId = sessionId;
    if (!activeSessionId) return; // starting is still in flight; nothing to stop yet

    stoppingRef.current = true;
    setError(null);
    setStatus("stopping");

    stopSimulation(activeSessionId).then((result) => {
      stoppingRef.current = false;
      if (!mountedRef.current) return;
      // Mark inactive before disconnect() so the connectionState-closed
      // effect above (which reacts to the resulting "closed" state)
      // sees an already-inactive session and leaves this resolution alone.
      sessionActiveRef.current = false;
      if (result.ok) {
        stream.disconnect();
        setSessionId(null);
        setScenarioId(null);
        setStatus("stopped");
      } else {
        setError(result.error.message);
        setStatus("error");
      }
    });
  }, [sessionId, stream]);

  return {
    status,
    sessionId,
    scenarioId,
    latestFrame: stream.latestFrame,
    error,
    start,
    startExisting,
    pause,
    resume,
    stop,
  };
}

