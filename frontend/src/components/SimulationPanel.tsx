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
 * post-stent configuration. Sprint fix: this used to mean a separate
 * `GET /scenarios/{id}` fetch here, independent of the live stream --
 * which could (and structurally, always would) disagree with the
 * canonical simulation model's own stent state, since that second
 * fetch was the only signal actually wired to anything. It's now read
 * directly from `frame.vessel_geometry.stent_present` (Core Phase 2F
 * schema, sprint-fixed to carry the real value) -- the same canonical
 * per-session fact the backend's `VesselState.StentRegion` reports, so
 * there is exactly one stent-presence signal, not two. `null` only
 * before the first frame has arrived (unknown, never assumed false).
 *
 * Core Phase 2G: the "Vessel Visualization" card is retitled "Live
 * Vessel Monitor" and moved to read as this session's primary
 * monitoring view rather than an isolated decorative canvas -- purely
 * a heading/label change plus reusing the already-existing
 * `simulation.status`/`sessionId` values this component already
 * computes for the controls card, passed down as plain props. No new
 * API call, no new state, no change to `VesselCanvas`'s own data
 * contract (`frame`/`stentPresent`, unchanged).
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
 *
 * Sprint work (clinical/simulation integration): renders
 * `ClinicalContextPanel` (patient/procedure/vessel/lesion/stent
 * selection and creation) and unifies its result with the existing
 * Start/Stop controls -- one button, one `useSimulation()` instance,
 * not two competing session-start paths. When clinical context (a
 * selected patient) is present, Start creates and starts a
 * `MonitoringSession` (`POST /monitoring/sessions`, then
 * `.../start`, which -- sprint fix -- now also starts a real
 * simulation session server-side and returns its id/ws_url) and
 * attaches to it via `simulation.startExisting(...)`; with no
 * clinical context selected, Start falls back to the original plain
 * `simulation.start(scenarioId)` path, unchanged. Stop mirrors this:
 * it always stops the simulation session, and additionally stops the
 * linked `MonitoringSession` (if any) so the clinical record's status
 * doesn't drift from the simulation runtime it points at.
 */
import { useCallback, useEffect, useState } from "react";

import { getModels, getScenarios } from "../api/client";
import type { ScenarioSummary } from "../api/types";
import { createMonitoringSession, startMonitoringSession, stopMonitoringSession } from "../api/coreClient";
import type { MonitoringSession } from "../api/coreTypes";
import { useMetricsHistory } from "../hooks/useMetricsHistory";
import { useSimulation } from "../hooks/useSimulation";
import { ClinicalContextPanel } from "./ClinicalContextPanel";
import { MetricsPanel } from "./MetricsPanel";
import { MLPredictionPanel } from "./MLPredictionPanel";
import { VesselCanvas } from "./VesselCanvas";

const ACTIVE_STATUSES = new Set(["starting", "connecting", "running", "paused", "stopping"]);

export function SimulationPanel() {
  const [scenarios, setScenarios] = useState<ScenarioSummary[]>([]);
  const [scenariosError, setScenariosError] = useState<string | null>(null);
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>("");
  const [modelVersion, setModelVersion] = useState<string | null>(null);
  const [clinicalContext, setClinicalContext] = useState<{ patientId: string | null; procedureId: string | null }>({
    patientId: null,
    procedureId: null,
  });
  const [monitoringSession, setMonitoringSession] = useState<MonitoringSession | null>(null);
  const [clinicalStartError, setClinicalStartError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const simulation = useSimulation();
  const { history, metrics, metricsError } = useMetricsHistory(simulation.sessionId, simulation.latestFrame);

  const handleContextChange = useCallback(
    (context: { patientId: string | null; procedureId: string | null }) => setClinicalContext(context),
    []
  );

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

  const sessionActive = ACTIVE_STATUSES.has(simulation.status);
  const frame = simulation.latestFrame;
  const stentPresent = frame?.vessel_geometry?.stent_present ?? null;

  async function handleStart() {
    if (!selectedScenarioId || sessionActive || starting) return;
    setClinicalStartError(null);
    setMonitoringSession(null);

    if (!clinicalContext.patientId) {
      simulation.start(selectedScenarioId);
      return;
    }

    setStarting(true);
    const created = await createMonitoringSession({
      patient_id: clinicalContext.patientId,
      procedure_id: clinicalContext.procedureId,
      scenario_id: selectedScenarioId,
    });
    if (!created.ok) {
      setStarting(false);
      setClinicalStartError(created.error.message);
      return;
    }

    const started = await startMonitoringSession(created.data.session_id);
    setStarting(false);
    if (!started.ok) {
      setClinicalStartError(started.error.message);
      return;
    }
    if (!started.data.simulation_session_id || !started.data.ws_url) {
      // Should not happen for a scenario-bearing session (the backend
      // always links one -- see backend/app/api/monitoring.py), but
      // never fabricate a session to attach to if it somehow didn't.
      setClinicalStartError("Monitoring session started but no simulation session was linked.");
      return;
    }
    setMonitoringSession(started.data);
    simulation.startExisting(started.data.simulation_session_id, selectedScenarioId, started.data.ws_url);
  }

  // Reconciles the linked MonitoringSession's status whenever the real
  // simulation session ends, for ANY reason -- an explicit Stop click,
  // the trajectory finishing naturally, or a stream error -- not just
  // the button click. A single reconciliation path (rather than also
  // calling stopMonitoringSession inline from the Stop handler) avoids
  // a duplicate-call race between the two; a losing duplicate call is
  // harmless (the backend's stop transition is strict and simply
  // rejects an already-stopped session) but pointless to invite.
  useEffect(() => {
    if (!monitoringSession || monitoringSession.status !== "running") return;
    if (simulation.status !== "stopped" && simulation.status !== "error") return;
    stopMonitoringSession(monitoringSession.session_id).then((result) => {
      if (result.ok) setMonitoringSession(result.data);
    });
  }, [simulation.status, monitoringSession]);

  return (
    <>
      <ClinicalContextPanel
        onContextChange={handleContextChange}
        monitoringSession={monitoringSession}
        disabled={sessionActive}
      />
      <div className="dashboard">
      <div className="col-stack">
        <section aria-label="Simulation controls" className="card">
          <div className="card-header">
            <h2>Simulation</h2>
            {simulation.status !== "idle" && (
              <span className="status-badge" data-status={simulation.status} data-testid="simulation-status">
                <span className="chip-dot" />
                {`Status: ${simulation.status}`}
              </span>
            )}
          </div>

          {scenariosError && <p role="alert" className="alert">Could not load scenarios: {scenariosError}</p>}

          <div className="sim-controls-row">
            <div className="field">
              <label htmlFor="scenario-select">Scenario</label>
              <select
                id="scenario-select"
                className="select"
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
            </div>
          </div>

          <div className="btn-row">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleStart}
              disabled={!selectedScenarioId || sessionActive || starting}
            >
              {clinicalContext.patientId ? "Start Monitoring" : "Start"}
            </button>
            <button
              type="button"
              className="btn btn-danger"
              onClick={simulation.stop}
              disabled={simulation.sessionId === null || simulation.status === "stopping"}
            >
              Stop
            </button>
            <button type="button" className="btn" onClick={simulation.pause} disabled={simulation.status !== "running"}>
              Pause
            </button>
            <button type="button" className="btn" onClick={simulation.resume} disabled={simulation.status !== "paused"}>
              Resume
            </button>
          </div>

          {simulation.error && <p role="alert" className="alert">{simulation.error}</p>}
          {clinicalStartError && <p role="alert" className="alert">{clinicalStartError}</p>}

          {simulation.sessionId && (
            <dl className="session-meta">
              <div className="session-meta-item">
                <dt>Session ID</dt>
                <dd data-testid="session-id">{simulation.sessionId}</dd>
              </div>
              <div className="session-meta-item">
                <dt>Elapsed time</dt>
                <dd>{frame ? `${frame.t.toFixed(2)} s` : "--"}</dd>
              </div>
              <div className="session-meta-item">
                <dt>Scenario</dt>
                <dd>{simulation.scenarioId}</dd>
              </div>
            </dl>
          )}
        </section>

        <section aria-label="Live vessel monitor card" className="card">
          <div className="card-header">
            <h2>Live Vessel Monitor</h2>
            {simulation.status !== "idle" && (
              <span className="status-badge" data-status={simulation.status}>
                <span className="chip-dot" />
                {`Status: ${simulation.status}`}
              </span>
            )}
          </div>
          <VesselCanvas frame={frame} stentPresent={stentPresent} />
        </section>
      </div>

      <div className="col-stack">
        <section aria-label="Live readouts" className="card">
          <h2>Live Readouts</h2>

          {simulation.status !== "idle" && (
            <div aria-label="Live stream" data-testid="stream-status">
              {frame ? (
                <>
                  <div className="readout-grid">
                    <div className="readout">
                      <div className="readout-label">Pressure, proximal</div>
                      <div className="readout-value">
                        {frame.pressure.proximal.toFixed(1)}
                        <span className="readout-unit">mmHg</span>
                      </div>
                    </div>
                    <div className="readout">
                      <div className="readout-label">Pressure, distal</div>
                      <div className="readout-value">
                        {frame.pressure.distal.toFixed(1)}
                        <span className="readout-unit">mmHg</span>
                      </div>
                    </div>
                    <div className="readout">
                      <div className="readout-label">Flow, proximal</div>
                      <div className="readout-value">
                        {frame.flow.proximal.toFixed(2)}
                        <span className="readout-unit">mL/s</span>
                      </div>
                    </div>
                    <div className="readout">
                      <div className="readout-label">Flow, distal</div>
                      <div className="readout-value">
                        {frame.flow.distal.toFixed(2)}
                        <span className="readout-unit">mL/s</span>
                      </div>
                    </div>
                  </div>
                  {/* Kept as the historical machine-readable testid/format
                      SimulationPanel.test.tsx asserts on -- visually hidden,
                      not a second visible copy of the readouts above. */}
                  <dl data-testid="latest-frame" className="visually-hidden">
                    <dt>Simulation time (s)</dt>
                    <dd>{frame.t.toFixed(3)}</dd>
                    <dt>Pressure, proximal / distal (mmHg)</dt>
                    <dd>
                      {frame.pressure.proximal.toFixed(1)} / {frame.pressure.distal.toFixed(1)}
                    </dd>
                    <dt>Flow, proximal / distal (mL/s)</dt>
                    <dd>
                      {frame.flow.proximal.toFixed(2)} / {frame.flow.distal.toFixed(2)}
                    </dd>
                    <dt>ML prediction</dt>
                    <dd data-testid="ml-prediction">
                      {frame.ml_prediction
                        ? `${frame.ml_prediction.flow_state} (confidence ${frame.ml_prediction.confidence.toFixed(2)})`
                        : "not yet available"}
                    </dd>
                  </dl>
                </>
              ) : (
                <p className="ml-placeholder">Waiting for the first simulation frame...</p>
              )}
            </div>
          )}

          {simulation.status === "idle" && (
            <p className="ml-placeholder">Start a simulation to see live pressure/flow readouts.</p>
          )}
        </section>

        <MLPredictionPanel
          status={simulation.status}
          prediction={frame?.ml_prediction ?? null}
          error={simulation.error}
          modelVersion={modelVersion}
          mlAvailable={frame?.ml_available ?? true}
        />
      </div>

      <div className="dashboard-lower">
        <MetricsPanel history={history} sessionMetrics={metrics} metricsError={metricsError} />
      </div>
      </div>
    </>
  );
}
