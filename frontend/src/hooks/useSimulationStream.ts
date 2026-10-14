/**
 * Reusable WebSocket abstraction for the Phase 5 streaming endpoint
 * (Section 24: `WS /simulation/{id}/stream`; Section 27: "streaming
 * state via a dedicated WebSocket hook feeding a small local store").
 * This is transport/lifecycle/control state only -- no Canvas, chart,
 * or visualization logic lives here (that's a later Phase 6 step).
 *
 * Reconnection policy: deliberately manual/explicit, not automatic.
 * Neither Section 24 nor the actual `simulation_stream.py`
 * implementation specifies or requires client-driven auto-reconnect
 * (the backend's own disconnect-timeout cleanup already handles an
 * abandoned session server-side); adding aggressive reconnect here
 * would risk reconnect storms and duplicate sockets for one session
 * with no architectural basis. A consuming component can call
 * `connect(wsUrl)` again explicitly if it wants to retry.
 *
 * Malformed-message safety: every incoming payload is JSON-parsed and
 * structurally validated against the real `StreamFrame` shape before
 * being exposed as `latestFrame` -- arbitrary or malformed JSON is
 * silently dropped, never thrown, so it can never crash the
 * consuming UI.
 *
 * Stale-connection safety: `connect()` tears down any previous socket
 * first, and every socket event handler is guarded by a generation
 * counter so a late event from a superseded/closed socket can never
 * overwrite state for a newer session. Unmounting a consuming
 * component runs the same teardown, so no state update ever fires
 * after unmount.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import type {
  ComparisonFrame,
  ComparisonSummary,
  ProgressionFrame,
  TrendFrame,
  GeometrySummary,
  MLPredictionFrame,
  PressureReading,
  ReferenceFrame,
  StreamControlMessage,
  StreamFrame,
  VelocityReading,
  VesselGeometryPayload,
  VesselGeometryPoint,
} from "../api/types";
import { COMPARISON_STATUSES, TREND_DIRECTIONS } from "../api/types";
import { resolveStreamUrl } from "../api/wsUrl";

// Mirrors backend.app.services.simulation_stream's WS_CLOSE_* constants
// exactly -- see that module for why these two codes exist.
const WS_CLOSE_SESSION_NOT_FOUND = 4404;
const WS_CLOSE_SESSION_ALREADY_STOPPED = 4409;
const WS_CLOSE_NORMAL = 1000;

export type StreamConnectionState = "idle" | "connecting" | "open" | "closed";

export type StreamCloseReason = "normal" | "session_not_found" | "session_already_stopped" | "abnormal";

export interface StreamCloseInfo {
  code: number;
  reason: StreamCloseReason;
  /** Always safe to render directly -- never a raw protocol/debug string. */
  message: string;
}

export interface UseSimulationStreamResult {
  connectionState: StreamConnectionState;
  /** Most recently received, validated `StreamFrame`, or `null` before the first one arrives. */
  latestFrame: StreamFrame | null;
  /** True while the socket is open (regardless of client-requested pause). */
  isStreaming: boolean;
  /** True after `pause()` and before the next `resume()`; client-tracked, since the backend sends no ack. */
  isPaused: boolean;
  /** User-safe error message, or `null`. Never a stack trace or filesystem path. */
  error: string | null;
  /** Set once the socket closes; cleared again by the next `connect()`. */
  closeInfo: StreamCloseInfo | null;
  /** Opens a new stream connection for the given (possibly relative) backend `ws_url`. */
  connect: (wsUrl: string) => void;
  /** Closes the current connection, if any, without waiting for a server close frame. */
  disconnect: () => void;
  pause: () => void;
  resume: () => void;
  stop: () => void;
}

function isPressureReading(value: unknown): value is PressureReading {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  return typeof r.proximal === "number" && typeof r.distal === "number";
}

function isFlowReading(value: unknown): value is PressureReading {
  return isPressureReading(value); // identical shape: { proximal: number; distal: number }
}

function isGeometrySummary(value: unknown): value is GeometrySummary {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  return (
    typeof r.baseline_radius_mm === "number" &&
    typeof r.effective_radius_mm === "number" &&
    typeof r.vessel_length_mm === "number" &&
    typeof r.stenosis_length_mm === "number"
  );
}

function isMlPredictionFrame(value: unknown): value is MLPredictionFrame {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  return typeof r.flow_state === "string" && typeof r.confidence === "number";
}

function isVesselGeometryPoint(value: unknown): value is VesselGeometryPoint {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  return (
    typeof r.s_frac === "number" &&
    typeof r.upper_x_mm === "number" &&
    typeof r.upper_y_mm === "number" &&
    typeof r.lower_x_mm === "number" &&
    typeof r.lower_y_mm === "number"
  );
}

function isVesselGeometryPayload(value: unknown): value is VesselGeometryPayload {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  if (!Array.isArray(r.points) || !r.points.every(isVesselGeometryPoint)) return false;
  if (r.stenosis_s_start_frac !== null && typeof r.stenosis_s_start_frac !== "number") return false;
  if (r.stenosis_s_end_frac !== null && typeof r.stenosis_s_end_frac !== "number") return false;
  return true;
}

function isVelocityReading(value: unknown): value is VelocityReading {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  return typeof r.baseline_m_s === "number" && typeof r.stenosis_m_s === "number";
}

/** Absent, `null`, or a value `check` accepts -- the convention every
 * additive, backward-compatible frame field uses. */
function isOptional(value: unknown, check: (v: unknown) => boolean): boolean {
  return value === undefined || value === null || check(value);
}

function isReferenceFrame(value: unknown): value is ReferenceFrame {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  return (
    typeof r.label === "string" &&
    isPressureReading(r.pressure) &&
    isFlowReading(r.flow) &&
    isVelocityReading(r.velocity) &&
    isGeometrySummary(r.geometry) &&
    isOptional(r.vessel_geometry, isVesselGeometryPayload)
  );
}

const COMPARISON_NUMBER_FIELDS = [
  "pressure_difference_mmhg",
  "pressure_difference_pct",
  "flow_difference_ml_s",
  "flow_difference_pct",
  "patient_pressure_drop_mmhg",
  "reference_pressure_drop_mmhg",
  "pressure_drop_ratio",
  "pressure_drop_difference_mmhg",
  "stenosis_velocity_difference_m_s",
  "stenosis_velocity_ratio",
] as const;

const COMPARISON_SUMMARY_NUMBER_FIELDS = [
  "patient_stenosis_pct",
  "reference_stenosis_pct",
  "stenosis_difference_pct_points",
  "patient_min_lumen_diameter_mm",
  "reference_min_lumen_diameter_mm",
  "min_lumen_diameter_difference_mm",
  "patient_lumen_area_mm2",
  "reference_lumen_area_mm2",
  "lumen_area_difference_mm2",
  "lumen_area_pct_of_reference",
  "patient_peak_pressure_drop_mmhg",
  "reference_peak_pressure_drop_mmhg",
  "peak_pressure_drop_difference_mmhg",
  "peak_pressure_drop_ratio",
  "patient_peak_stenosis_velocity_m_s",
  "reference_peak_stenosis_velocity_m_s",
  "peak_stenosis_velocity_difference_m_s",
  "peak_stenosis_velocity_ratio",
  "patient_resistance_pa_s_m3",
  "reference_resistance_pa_s_m3",
  "resistance_ratio",
  "within_healthy_range_max_ratio",
  "deviating_max_ratio",
] as const satisfies readonly (keyof ComparisonSummary)[];

function isComparisonSummary(value: unknown): value is ComparisonSummary {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  return COMPARISON_SUMMARY_NUMBER_FIELDS.every((name) => typeof r[name] === "number");
}

function isNumberOrNull(value: unknown): boolean {
  return value === null || typeof value === "number";
}

function isProgressionFrame(value: unknown): value is ProgressionFrame {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  return (
    typeof r.label === "string" &&
    typeof r.effectiveness === "number" &&
    typeof r.residual_stenosis_pct === "number" &&
    typeof r.fraction_complete === "number" &&
    typeof r.active === "boolean" &&
    typeof r.start_effectiveness === "number" &&
    typeof r.final_effectiveness === "number" &&
    typeof r.duration_s === "number" &&
    (r.shape === "linear" || r.shape === "sigmoid")
  );
}

function isTrendFrame(value: unknown): value is TrendFrame {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  return (
    typeof r.direction === "string" &&
    (TREND_DIRECTIONS as readonly string[]).includes(r.direction) &&
    typeof r.rate_per_s === "number" &&
    typeof r.window_s === "number" &&
    isNumberOrNull(r.next_threshold) &&
    isNumberOrNull(r.seconds_to_next_threshold)
  );
}

function isComparisonFrame(value: unknown): value is ComparisonFrame {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  if (!COMPARISON_NUMBER_FIELDS.every((name) => typeof r[name] === "number")) return false;
  if (r.ml_flow_state !== null && typeof r.ml_flow_state !== "string") return false;
  if (r.ml_confidence !== null && typeof r.ml_confidence !== "number") return false;
  if (r.ml_agrees_with_status !== null && typeof r.ml_agrees_with_status !== "boolean") return false;
  if (!isComparisonSummary(r.summary)) return false;
  if (!isOptional(r.progression, isProgressionFrame)) return false;
  if (!isOptional(r.trend, isTrendFrame)) return false;
  return typeof r.status === "string" && (COMPARISON_STATUSES as readonly string[]).includes(r.status);
}

/** Exported for the frame-schema parity test against a real backend frame. */
export function isStreamFrame(value: unknown): value is StreamFrame {
  if (!value || typeof value !== "object") return false;
  const r = value as Record<string, unknown>;
  if (typeof r.t !== "number") return false;
  if (!isPressureReading(r.pressure)) return false;
  if (!isFlowReading(r.flow)) return false;
  if (!isGeometrySummary(r.geometry)) return false;
  if (r.ml_prediction !== null && !isMlPredictionFrame(r.ml_prediction)) return false;
  // Core ML integration: optional/backward-compatible, same convention
  // vessel_geometry already uses -- absent or a real boolean, nothing else.
  if (r.ml_available !== undefined && typeof r.ml_available !== "boolean") return false;
  // Core Phase 2F: optional/nullable for backward compatibility (an
  // older backend or fixture may omit it entirely) -- never required.
  if (
    r.vessel_geometry !== undefined &&
    r.vessel_geometry !== null &&
    !isVesselGeometryPayload(r.vessel_geometry)
  ) {
    return false;
  }
  // Monitoring redesign: additive, optional/nullable like vessel_geometry.
  if (!isOptional(r.velocity, isVelocityReading)) return false;
  if (!isOptional(r.reference, isReferenceFrame)) return false;
  if (!isOptional(r.comparison, isComparisonFrame)) return false;
  if (!isOptional(r.ml_window_index, (v) => typeof v === "number")) return false;
  return true;
}

function describeClose(code: number, wasClean: boolean): StreamCloseInfo {
  if (code === WS_CLOSE_SESSION_NOT_FOUND) {
    return { code, reason: "session_not_found", message: "This simulation session no longer exists." };
  }
  if (code === WS_CLOSE_SESSION_ALREADY_STOPPED) {
    return { code, reason: "session_already_stopped", message: "This simulation session has already stopped." };
  }
  // 1011 is the server reporting an internal error: an unexpected drop even when the close handshake completed.
  if (code === 1011) {
    return { code, reason: "abnormal", message: "The simulation stream closed unexpectedly." };
  }
  if (code === WS_CLOSE_NORMAL || wasClean) {
    return { code, reason: "normal", message: "The simulation stream ended." };
  }
  return { code, reason: "abnormal", message: "The simulation stream closed unexpectedly." };
}

export function useSimulationStream(): UseSimulationStreamResult {
  const [connectionState, setConnectionState] = useState<StreamConnectionState>("idle");
  const [latestFrame, setLatestFrame] = useState<StreamFrame | null>(null);
  const [isPaused, setIsPaused] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [closeInfo, setCloseInfo] = useState<StreamCloseInfo | null>(null);

  const socketRef = useRef<WebSocket | null>(null);
  // Incremented on every connect()/teardown so in-flight event handlers
  // from a superseded socket can detect they're stale and no-op.
  const generationRef = useRef(0);

  const teardown = useCallback(() => {
    generationRef.current += 1;
    const socket = socketRef.current;
    socketRef.current = null;
    if (socket) {
      socket.onopen = null;
      socket.onmessage = null;
      socket.onerror = null;
      socket.onclose = null;
      if (socket.readyState === WebSocket.OPEN || socket.readyState === WebSocket.CONNECTING) {
        socket.close();
      }
    }
  }, []);

  const disconnect = useCallback(() => {
    teardown();
    setConnectionState("closed");
    setIsPaused(false);
  }, [teardown]);

  const connect = useCallback(
    (wsUrl: string) => {
      teardown();
      const generation = generationRef.current;

      setError(null);
      setCloseInfo(null);
      setLatestFrame(null);
      setIsPaused(false);
      setConnectionState("connecting");

      let socket: WebSocket;
      try {
        socket = new WebSocket(resolveStreamUrl(wsUrl));
      } catch {
        setConnectionState("closed");
        setError("Could not open the simulation stream.");
        return;
      }
      socketRef.current = socket;

      socket.onopen = () => {
        if (generationRef.current !== generation) return;
        setConnectionState("open");
      };

      socket.onmessage = (event) => {
        if (generationRef.current !== generation) return;
        let parsed: unknown;
        try {
          parsed = JSON.parse(event.data as string);
        } catch {
          return; // malformed frame -- dropped, never crashes the UI
        }
        if (!isStreamFrame(parsed)) return;
        setLatestFrame(parsed);
      };

      socket.onerror = () => {
        if (generationRef.current !== generation) return;
        setError("The simulation stream encountered a connection error.");
      };

      socket.onclose = (event) => {
        if (generationRef.current !== generation) return;
        socketRef.current = null;
        setConnectionState("closed");
        setIsPaused(false);
        setCloseInfo(describeClose(event.code, event.wasClean));
      };
    },
    [teardown]
  );

  const sendControl = useCallback((action: StreamControlMessage["action"]) => {
    const socket = socketRef.current;
    if (!socket || socket.readyState !== WebSocket.OPEN) return;
    const message: StreamControlMessage = { action };
    socket.send(JSON.stringify(message));
  }, []);

  const pause = useCallback(() => {
    sendControl("pause");
    setIsPaused(true);
  }, [sendControl]);

  const resume = useCallback(() => {
    sendControl("resume");
    setIsPaused(false);
  }, [sendControl]);

  const stop = useCallback(() => {
    sendControl("stop");
  }, [sendControl]);

  useEffect(() => {
    return () => {
      teardown();
    };
  }, [teardown]);

  return {
    connectionState,
    latestFrame,
    isStreaming: connectionState === "open",
    isPaused,
    error,
    closeInfo,
    connect,
    disconnect,
    pause,
    resume,
    stop,
  };
}
