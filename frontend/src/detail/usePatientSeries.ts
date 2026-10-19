/**
 * The series a patient's detail view plots: the session's history (loaded once when the view opens, so
 * history is there immediately), then each live frame as it arrives. Two series: the 4 Hz samples (for
 * the deviation, the status and the KPIs) and one aggregate per cardiac cycle (for the pressure, flow and
 * velocity lines). The two join without duplicating time, and both lists are capped in memory.
 */
import { useEffect, useState } from "react";

import { getSimulationHistory } from "../api/historyClient";
import type { BeatPoint, SeriesPoint } from "../api/historyTypes";
import type { StreamFrame } from "../api/types";
import { appendBeat, appendPoint, mergeBeats, mergeHistory, seriesPointFromFrame } from "./series";

export type HistoryState = "loading" | "ready" | "error";

export interface PatientSeries {
  points: SeriesPoint[];
  beats: BeatPoint[];
  historyState: HistoryState;
}

export function usePatientSeries(sessionId: string | null, latestFrame: StreamFrame | null): PatientSeries {
  const [points, setPoints] = useState<SeriesPoint[]>([]);
  const [beats, setBeats] = useState<BeatPoint[]>([]);
  const [historyState, setHistoryState] = useState<HistoryState>("loading");

  // A different session starts from its own history: drop the old session's series first.
  useEffect(() => {
    setPoints([]);
    setBeats([]);
    if (sessionId === null) {
      setHistoryState("loading");
      return;
    }
    let cancelled = false;
    setHistoryState("loading");
    getSimulationHistory(sessionId).then((result) => {
      if (cancelled) return;
      if (!result.ok) {
        setHistoryState("error");
        return;
      }
      setPoints((live) => mergeHistory(result.data.points, live));
      setBeats((live) => mergeBeats(result.data.beats, live));
      setHistoryState("ready");
    });
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  // Each new frame adds one sample point (at the sample rate) and, when a new cycle has completed, one beat.
  useEffect(() => {
    if (latestFrame === null) return;
    const point = seriesPointFromFrame(latestFrame, new Date().toISOString());
    if (point !== null) setPoints((current) => appendPoint(current, point));
    const beat = latestFrame.beat ?? null;
    if (beat !== null) setBeats((current) => appendBeat(current, beat));
  }, [latestFrame]);

  return { points, beats, historyState };
}
