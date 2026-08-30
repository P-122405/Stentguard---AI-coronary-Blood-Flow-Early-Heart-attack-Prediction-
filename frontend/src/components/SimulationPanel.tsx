/**
 * Minimal simulation-session control surface (Section 12 of the Step
 * 2 brief, extended by Steps 3-5): select a real, backend-registered
 * scenario id, then drive the whole session lifecycle through
 * `useSimulation()` (Phase 6 Step 4) -- this component no longer
 * calls the REST start/stop endpoints or the WebSocket stream hook
 * directly, and no longer knows about `ws_url`, WebSocket lifecycle
 * events, or the control-message wire format. It shows the live
 * `StreamFrame` both as raw values (a deliberately minimal/textual
 * debug view, unchanged since Step 4) and via `VesselCanvas` (Step
 * 5's Canvas 2D visualization). Charts and the ML prediction panel
 * (later Phase 6 steps) are not this component's concern.
 *
 * `VesselCanvas` needs to know whether the active scenario is a
 * post-stent configuration, which `StreamFrame` itself never carries
 * (that's a per-scenario, not per-frame, fact -- see
 * `VesselCanvas.tsx`'s own module docstring). This component owns
 * fetching that single extra field (`GET /scenarios/{id}`, already
 * implemented in Phase 5) and passing it down as a plain prop --
 * `VesselCanvas` itself never gains API knowledge.
 *
 * Step 6 adds `MetricsPanel` (time-series pressure/flow charts + the
 * real `GET /metrics/{session_id}` summary) the same way: this
 * component owns `useMetricsHistory()` (the accumulation/fetch logic)
 * and passes its result down as plain props -- `MetricsPanel` itself
 * never gains API/WebSocket knowledge either.
 *
 * Step 7 adds `MLPredictionPanel` the same way again: it displays
 * `simulation.latestFrame.ml_prediction` (already the sole
 * authoritative prediction -- see `MLPredictionPanel.tsx`'s own
 * module docstring for why this component deliberately never calls
 * `POST /ml/predict`) plus `model_version`, fetched once from the
 * already-existing `GET /ml/models` (Step 2's `getModels()`) -- the
 * same read-only endpoint `StatusOverview` already uses, not a new
 * one.
 */
import { useEffect, useState } from "react";

import { getModels, getScenario, getScenarios } from "../api/client";
import type { ScenarioSummary } from "../api/types";
import { useMetricsHistory } from "../hooks/useMetricsHistory";
import { useSimulation } from "../hooks/useSimulation";
import { MetricsPanel } from "./MetricsPanel";
import { MLPredictionPanel } from "./MLPredictionPanel";
import { VesselCanvas } from "./VesselCanvas";

const ACTIVE_STATUSES = new Set(["starting", "connecting", "running", "paused", "stopping"]);

export function SimulationPanel() {
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [scenariosError, setScenariosError] = useState<string | null>(null);
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>("");
  const [stentPresent, setStentPresent] = useState<boolean | null>(null);
  const [modelVersion, setModelVersion] = useState<string | null>(null);
  const simulation = useSimulation();
  const { history, metrics, metricsError } = useMetricsHistory(simulation.sessionId, simulation.latestFrame);

  useEffect(() => {
    let cancelled = false;
    getModels().then((result) => {
      if (cancelled) return;
      if (result.ok && result.data.models.length > 0) {
        setModelVersion(result.data.models[0].model_version);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    getScenarios().then((result) => {
      if (cancelled) return;
      if (result.ok) {
        setScenarios(result.data.scenarios);
        if (result.data.scenarios.length > 0) {
          setSelectedScenarioId(result.data.scenarios[0].id);
        }
      } else {
        setScenariosError(result.error.message);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const activeScenarioId = simulation.scenarioId;
    if (!activeScenarioId) {
      setStentPresent(null);
      return;
    }
    let cancelled = false;
    setStentPresent(null); // unknown until the fetch below resolves -- never assumed false
    getScenario(activeScenarioId).then((result) => {
      if (cancelled) return;
      setStentPresent(result.ok ? result.data.stent.present : null);
    });
    return () => {
      cancelled = true;
    };
  }, [simulation.scenarioId]);

  const sessionActive = ACTIVE_STATUSES.has(simulation.status);

  return (
    <section aria-label="Simulation controls">
      <h2>Simulation</h2>

      {scenariosError && <p role="alert">Could not load scenarios: {scenariosError}</p>}

      <label>
        Scenario
        <select
          value={selectedScenarioId}
          onChange={(event) => setSelectedScenarioId(event.target.value)}
          disabled={scenarios.length === 0 || sessionActive}
        >
          {scenarios.map((scenario) => (
            <option key={scenario.id} value={scenario.id}>
              {scenario.label}
            </option>
          ))}
        </select>
      </label>

      <button
        type="button"
        onClick={() => simulation.start(selectedScenarioId)}
        disabled={!selectedScenarioId || sessionActive}
      >
        Start
      </button>
      <button type="button" onClick={simulation.stop} disabled={simulation.sessionId === null || simulation.status === "stopping"}>
        Stop
      </button>
      <button type="button" onClick={simulation.pause} disabled={simulation.status !== "running"}>
        Pause
      </button>
      <button type="button" onClick={simulation.resume} disabled={simulation.status !== "paused"}>
        Resume
      </button>

      {simulation.error && <p role="alert">{simulation.error}</p>}

      <VesselCanvas frame={simulation.latestFrame} stentPresent={stentPresent} />

      <MetricsPanel history={history} sessionMetrics={metrics} metricsError={metricsError} />

      <MLPredictionPanel
        status={simulation.status}
        prediction={simulation.latestFrame?.ml_prediction ?? null}
        error={simulation.error}
        modelVersion={modelVersion}
      />

      {simulation.sessionId && (
        <dl>
          <dt>Session ID</dt>
          <dd data-testid="session-id">{simulation.sessionId}</dd>
        </dl>
      )}

      {simulation.status !== "idle" && (
        <div aria-label="Live stream" data-testid="stream-status">
          <p data-testid="simulation-status">Status: {simulation.status}</p>

          {simulation.latestFrame && (
            <dl data-testid="latest-frame">
              <dt>Simulation time (s)</dt>
              <dd>{simulation.latestFrame.t.toFixed(3)}</dd>
              <dt>Pressure, proximal / distal (mmHg)</dt>
              <dd>
                {simulation.latestFrame.pressure.proximal.toFixed(1)} /{" "}
                {simulation.latestFrame.pressure.distal.toFixed(1)}
              </dd>
              <dt>Flow, proximal / distal (mL/s)</dt>
              <dd>
                {simulation.latestFrame.flow.proximal.toFixed(2)} / {simulation.latestFrame.flow.distal.toFixed(2)}
              </dd>
              <dt>ML prediction</dt>
              <dd data-testid="ml-prediction">
                {simulation.latestFrame.ml_prediction
                  ? `${simulation.latestFrame.ml_prediction.flow_state} (confidence ${simulation.latestFrame.ml_prediction.confidence.toFixed(2)})`
                  : "not yet available"}
              </dd>
            </dl>
          )}
        </div>
      )}
    </section>
  );
}
