/**
 * Whole-session trace for the charts that must show the climb from the
 * start (the deviation chart and "Narrowing over time"), plus every
 * overall-status change -- the source of both the alert banner and the
 * chart's status-change markers, so the two always agree.
 *
 * Memory is bounded: when the trace reaches `MAX_TRACE_POINTS` it keeps
 * every other point and doubles the minimum spacing between new points,
 * so an hour-long session still holds at most `MAX_TRACE_POINTS` points
 * spread evenly over the whole session. Status changes are few and are
 * all kept. Every value is a backend frame value; nothing is computed
 * here beyond choosing which frames to keep.
 */
import { useEffect, useRef, useState } from "react";

import type { ComparisonStatus, StreamFrame } from "../api/types";

export const MAX_TRACE_POINTS = 400;

export interface TracePoint {
  t: number;
  ratio: number;
  narrowingPct: number;
}

export interface StatusChange {
  /** Simulated time of the first frame with the new status. */
  t: number;
  from: ComparisonStatus;
  to: ComparisonStatus;
  /** Wall-clock time the change was seen (ISO string). */
  at: string;
}

export interface SessionTrace {
  points: TracePoint[];
  /** Minimum simulated time between kept points; doubles at each halving. */
  spacingS: number;
  statusChanges: StatusChange[];
}

const EMPTY: SessionTrace = { points: [], spacingS: 0, statusChanges: [] };

/** Append one point, halving the trace when it is full. Pure, for testing. */
export function appendTracePoint(trace: SessionTrace, point: TracePoint, maxPoints = MAX_TRACE_POINTS): SessionTrace {
  const last = trace.points[trace.points.length - 1];
  if (last && point.t - last.t < trace.spacingS) return trace;
  let points = [...trace.points, point];
  let spacingS = trace.spacingS;
  if (points.length > maxPoints) {
    points = points.filter((_, i) => i % 2 === 0 || i === points.length - 1);
    const span = points[points.length - 1].t - points[0].t;
    spacingS = Math.max(spacingS * 2, span / maxPoints);
  }
  return { ...trace, points, spacingS };
}

export function useSessionTrace(sessionId: string | null, latestFrame: StreamFrame | null): SessionTrace {
  const [trace, setTrace] = useState<SessionTrace>(EMPTY);
  const activeSession = useRef<string | null>(null);
  const lastStatus = useRef<ComparisonStatus | null>(null);

  useEffect(() => {
    if (sessionId === activeSession.current) return;
    activeSession.current = sessionId;
    lastStatus.current = null;
    setTrace(EMPTY);
  }, [sessionId]);

  useEffect(() => {
    const comparison = latestFrame?.comparison;
    if (!latestFrame || !comparison) return;
    const status = comparison.status;
    const previous = lastStatus.current;
    lastStatus.current = status;
    setTrace((current) => {
      let next = appendTracePoint(current, {
        t: latestFrame.t,
        ratio: comparison.pressure_drop_ratio,
        narrowingPct: comparison.progression?.residual_stenosis_pct ?? comparison.summary.patient_stenosis_pct,
      });
      if (previous !== null && previous !== status) {
        next = {
          ...next,
          statusChanges: [...next.statusChanges, { t: latestFrame.t, from: previous, to: status, at: new Date().toISOString() }],
        };
      }
      return next;
    });
  }, [latestFrame]);

  return trace;
}
