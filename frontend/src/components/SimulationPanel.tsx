/**
 * The monitoring dashboard (monitoring redesign): a continuous monitor
 * for stented patients, compared live against a healthy reference of the
 * same vessel.
 *
 * FLOW: the entry point is the patient list (`PatientList`, fed by
 * `GET /monitoring/patient-overview`). Selecting a patient loads their
 * vessel, procedure and record; Start Monitoring is enabled only when
 * the patient has a vessel with a deployed stent (otherwise the backend's
 * reason is shown). Start creates a `MonitoringSession` for that vessel
 * (`vessel_id`, never a scenario id), starts it -- which starts the
 * linked simulation session server-side -- and attaches to its
 * WebSocket stream via `useSimulation().startExisting`. The stream runs
 * until Stop (or until the page/socket goes away, which the backend also
 * treats as stop).
 *
 * WHAT IS SHOWN: the patient vessel above the "Healthy reference
 * (simulated)" vessel at one shared scale (`VesselCanvas` x2), a
 * Comparison panel with the backend-computed `frame.comparison` block
 * and a running elapsed-time clock, patient-vs-reference readouts, the
 * ML panel, and pressure/flow charts with patient (solid) and reference
 * (dashed) lines over a rolling `MAX_HISTORY_POINTS` window. The
 * reference is a simulated comparator -- the same vessel with 0%
 * stenosis and no stent -- never a real patient, and is labelled that
 * way everywhere.
 *
 * The scenario dropdown is gone from the dashboard. The backend's preset
 * scenarios, `/scenarios` routes and registry still exist (dataset
 * generation and tests depend on them); only the UI control was removed.
 * The patient/procedure/vessel/lesion/stent creation forms
 * (`ClinicalContextPanel`, unchanged) live in a secondary, collapsed
 * "Add patient" section at the bottom; anything created there appears in
 * the patient list.
 *
 * Every hemodynamic or comparison value rendered here is read from the
 * stream as-is -- this component computes no physics and no comparison
 * metric of its own.
 */
import { useCallback, useEffect, useMemo, useState } from "react";

import { getModels } from "../api/client";
import {
  createMonitoringSession,
  getMonitoringSession,
  getPatient,
  getPatientOverview,
  getProcedure,
  getSessionEvents,
  getVesselState,
  startMonitoringSession,
  stopMonitoringSession,
} from "../api/coreClient";
import type {
  MonitoringEvent,
  MonitoringSession,
  Patient,
  PatientOverviewEntry,
  Procedure,
  VesselState,
} from "../api/coreTypes";
import type { StreamFrame } from "../api/types";
import { useMetricsHistory } from "../hooks/useMetricsHistory";
import { useSimulation } from "../hooks/useSimulation";
import { ClinicalContextPanel } from "./ClinicalContextPanel";
import { ComparisonPanel } from "./ComparisonPanel";
import { EventTimeline } from "./core/EventTimeline";
import { MonitoringSessionSummary } from "./core/MonitoringSessionSummary";
import { PatientHeader } from "./core/PatientHeader";
import { ProcedureSummary } from "./core/ProcedureSummary";
import { VesselSummary } from "./core/VesselSummary";
import { MetricsPanel } from "./MetricsPanel";
import { MLPredictionPanel } from "./MLPredictionPanel";
import { PatientList } from "./PatientList";
import { VesselCanvas } from "./VesselCanvas";

export const REFERENCE_LABEL = "Healthy reference (simulated)";

const ACTIVE_STATUSES = new Set(["starting", "connecting", "running", "paused", "stopping"]);

/** Presentational-only mapping from the `useSimulation()` status to a
 * "connection" label for the STATUS band. */
function connectionLabel(status: string): string {
  if (status === "running" || status === "paused") return "connected";
  if (status === "starting" || status === "connecting" || status === "stopping") return "connecting";
  if (status === "error") return "error";
  return "disconnected";
}

/** The reference run reshaped as a `StreamFrame`, so the same
 * `VesselCanvas` can draw it. Every value is the backend's reference
 * value; there is no ML prediction for the reference. */
function referenceAsFrame(frame: StreamFrame | null): StreamFrame | null {
  if (!frame?.reference) return null;
  const ref = frame.reference;
  return {
    t: frame.t,
    pressure: ref.pressure,
    flow: ref.flow,
    geometry: ref.geometry,
    ml_prediction: null,
    ml_available: true,
    vessel_geometry: ref.vessel_geometry ?? null,
  };
}

export function SimulationPanel() {
  const [patients, setPatients] = useState<PatientOverviewEntry[]>([]);
  const [patientsLoading, setPatientsLoading] = useState(true);
  const [patientsError, setPatientsError] = useState<string | null>(null);
  const [overviewVersion, setOverviewVersion] = useState(0);

  const [selectedEntry, setSelectedEntry] = useState<PatientOverviewEntry | null>(null);
  const [selectedPatient, setSelectedPatient] = useState<Patient | null>(null);
  const [selectedProcedure, setSelectedProcedure] = useState<Procedure | null>(null);
  const [vesselState, setVesselState] = useState<VesselState | null>(null);
  const [events, setEvents] = useState<MonitoringEvent[]>([]);

  const [monitoringSession, setMonitoringSession] = useState<MonitoringSession | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [modelVersion, setModelVersion] = useState<string | null>(null);

  const simulation = useSimulation();
  const { history, metrics, metricsError } = useMetricsHistory(simulation.sessionId, simulation.latestFrame);

  const sessionActive = ACTIVE_STATUSES.has(simulation.status);
  const frame = simulation.latestFrame;
  const referenceFrame = useMemo(() => referenceAsFrame(frame), [frame]);
  const sharedViewPoints = useMemo(
    () => [...(frame?.vessel_geometry?.points ?? []), ...(frame?.reference?.vessel_geometry?.points ?? [])],
    [frame?.vessel_geometry, frame?.reference?.vessel_geometry]
  );

  useEffect(() => {
    let cancelled = false;
    getModels().then((result) => {
      if (cancelled) return;
      if (result.ok && result.data.models.length > 0) setModelVersion(result.data.models[0].model_version);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  // The patient list: loaded on mount, and again whenever something is
  // created under "Add patient".
  useEffect(() => {
    let cancelled = false;
    getPatientOverview().then((result) => {
      if (cancelled) return;
      setPatientsLoading(false);
      if (result.ok) {
        setPatients(result.data.patients);
        setPatientsError(null);
        setSelectedEntry((prev) =>
          prev ? (result.data.patients.find((p) => p.patient_id === prev.patient_id) ?? prev) : prev
        );
      } else {
        setPatientsError(result.error.message);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [overviewVersion]);

  const refreshPatientList = useCallback(() => setOverviewVersion((v) => v + 1), []);

  // Selecting a patient loads the records the CLINICAL STATUS section
  // shows -- the patient, their procedure, and their vessel's state.
  useEffect(() => {
    setSelectedPatient(null);
    setSelectedProcedure(null);
    setVesselState(null);
    if (!selectedEntry) return;
    let cancelled = false;
    getPatient(selectedEntry.patient_id).then((result) => {
      if (!cancelled && result.ok) setSelectedPatient(result.data);
    });
    if (selectedEntry.procedure_id) {
      getProcedure(selectedEntry.procedure_id).then((result) => {
        if (!cancelled && result.ok) setSelectedProcedure(result.data);
      });
    }
    if (selectedEntry.vessel_id) {
      getVesselState(selectedEntry.vessel_id).then((result) => {
        if (!cancelled && result.ok) setVesselState(result.data);
      });
    }
    return () => {
      cancelled = true;
    };
  }, [selectedEntry?.patient_id, selectedEntry?.procedure_id, selectedEntry?.vessel_id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Event history: re-read when the session changes and whenever the
  // stream reports a new comparison status or ML class (the two things
  // that write events server-side).
  const comparisonStatus = frame?.comparison?.status ?? null;
  const mlFlowState = frame?.ml_prediction?.flow_state ?? null;
  useEffect(() => {
    if (!monitoringSession) {
      setEvents([]);
      return;
    }
    let cancelled = false;
    getSessionEvents(monitoringSession.session_id).then((result) => {
      if (!cancelled && result.ok) setEvents(result.data.events);
    });
    return () => {
      cancelled = true;
    };
  }, [monitoringSession, comparisonStatus, mlFlowState]);

  function handleSelect(entry: PatientOverviewEntry) {
    if (sessionActive) return;
    setStartError(null);
    setMonitoringSession(null);
    setSelectedEntry(entry);
  }

  let startBlockedReason: string | null = null;
  if (!selectedEntry) startBlockedReason = "Select a patient from the list to start monitoring.";
  else if (!selectedEntry.monitorable) startBlockedReason = selectedEntry.not_monitorable_reason;

  async function handleStart() {
    if (!selectedEntry || !selectedEntry.monitorable || !selectedEntry.vessel_id || sessionActive || starting) return;
    setStartError(null);
    setMonitoringSession(null);
    setStarting(true);

    const created = await createMonitoringSession({
      patient_id: selectedEntry.patient_id,
      procedure_id: selectedEntry.procedure_id,
      vessel_id: selectedEntry.vessel_id,
    });
    if (!created.ok) {
      setStarting(false);
      setStartError(created.error.message);
      return;
    }
    const started = await startMonitoringSession(created.data.session_id);
    setStarting(false);
    if (!started.ok) {
      setStartError(started.error.message);
      return;
    }
    if (!started.data.simulation_session_id || !started.data.ws_url) {
      setStartError("Monitoring session started but no simulation session was linked.");
      return;
    }
    setMonitoringSession(started.data);
    simulation.startExisting(
      started.data.simulation_session_id,
      `Clinical: ${selectedEntry.vessel_name ?? "vessel"}`,
      started.data.ws_url
    );
  }

  // Reconciles the MonitoringSession whenever the simulation session
  // ends for any reason. If the backend already stopped it (it does so
  // itself when a socket disconnects), the stop call is rejected; the
  // real record is then re-read instead of being left stale.
  useEffect(() => {
    if (!monitoringSession || monitoringSession.status !== "running") return;
    if (simulation.status !== "stopped" && simulation.status !== "error") return;
    const sessionId = monitoringSession.session_id;
    stopMonitoringSession(sessionId).then((result) => {
      if (result.ok) {
        setMonitoringSession(result.data);
        return;
      }
      getMonitoringSession(sessionId).then((fresh) => {
        if (fresh.ok) setMonitoringSession(fresh.data);
      });
    });
  }, [simulation.status, monitoringSession]);

  const ref = frame?.reference ?? null;

  return (
    <div className="monitor-shell">
      <header className="monitor-header card" aria-label="Currently monitoring" data-testid="monitor-header">
        <div className="monitor-header-identity">
          {selectedEntry ? (
            <>
              <span className="monitor-header-eyebrow">{sessionActive ? "Currently monitoring" : "Selected patient"}</span>
              <span className="monitor-header-patient" data-testid="monitor-header-patient-name">
                {selectedEntry.label}
              </span>
              <span className="monitor-header-procedure" data-testid="monitor-header-procedure">
                {selectedEntry.vessel_name ?? "No vessel"} &middot; compared with: {REFERENCE_LABEL}
              </span>
            </>
          ) : (
            <span className="monitor-header-eyebrow" data-testid="monitor-header-no-patient">
              No patient selected -- choose one from the patient list
            </span>
          )}
        </div>
        {monitoringSession && (
          <span className="status-badge" data-status={monitoringSession.status} data-testid="monitor-header-monitoring-status">
            <span className="chip-dot" />
            {`Monitoring: ${monitoringSession.status}`}
          </span>
        )}
      </header>

      <PatientList
        patients={patients}
        loading={patientsLoading}
        error={patientsError}
        selectedPatientId={selectedEntry?.patient_id ?? null}
        onSelect={handleSelect}
        disabled={sessionActive}
      />

      <div className="monitor-layout">
        <section className="monitor-main card" aria-label="Live vessel monitor">
          <div className="card-header">
            <h2>Live Vessel Monitor</h2>
          </div>

          <div className="btn-row">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleStart}
              disabled={startBlockedReason !== null || sessionActive || starting}
            >
              Start Monitoring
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

          {startBlockedReason && !sessionActive && (
            <p className="start-blocked" data-testid="start-blocked-reason">
              {startBlockedReason}
            </p>
          )}
          {simulation.error && <p role="alert" className="alert">{simulation.error}</p>}
          {startError && <p role="alert" className="alert">{startError}</p>}

          {simulation.sessionId && (
            <dl className="session-meta">
              <div className="session-meta-item">
                <dt>Session ID</dt>
                <dd data-testid="session-id">{simulation.sessionId}</dd>
              </div>
              <div className="session-meta-item">
                <dt>Monitoring</dt>
                <dd>{simulation.scenarioId}</dd>
              </div>
            </dl>
          )}

          <div className="vessel-pair">
            <VesselCanvas
              frame={frame}
              stentPresent={frame?.vessel_geometry?.stent_present ?? null}
              title={selectedEntry ? `Patient vessel -- ${selectedEntry.label}` : "Patient vessel"}
              viewPoints={sharedViewPoints}
            />
            <VesselCanvas
              frame={referenceFrame}
              stentPresent={referenceFrame ? false : null}
              title={REFERENCE_LABEL}
              testId="reference-vessel-canvas"
              viewPoints={sharedViewPoints}
              showFlowStateIndicator={false}
            />
          </div>
        </section>

        <aside className="monitor-side">
          <ComparisonPanel comparison={frame?.comparison ?? null} elapsedSeconds={frame?.t ?? null} active={sessionActive} />

          <section aria-label="Live readouts" className="card">
            <h2>Hemodynamics</h2>
            {simulation.status !== "idle" && (
              <div aria-label="Live stream" data-testid="stream-status">
                {frame ? (
                  <>
                    <table className="readout-table" data-testid="readout-table">
                      <thead>
                        <tr>
                          <th scope="col">Now</th>
                          <th scope="col">Patient</th>
                          <th scope="col">{REFERENCE_LABEL}</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <th scope="row">Pressure, proximal (mmHg)</th>
                          <td>{frame.pressure.proximal.toFixed(2)}</td>
                          <td>{ref ? ref.pressure.proximal.toFixed(2) : "--"}</td>
                        </tr>
                        <tr>
                          <th scope="row">Pressure, distal (mmHg)</th>
                          <td>{frame.pressure.distal.toFixed(1)}</td>
                          <td>{ref ? ref.pressure.distal.toFixed(1) : "--"}</td>
                        </tr>
                        <tr>
                          <th scope="row">Flow (mL/s)</th>
                          <td>{frame.flow.proximal.toFixed(2)}</td>
                          <td>{ref ? ref.flow.proximal.toFixed(2) : "--"}</td>
                        </tr>
                        <tr>
                          <th scope="row">Velocity at lesion (m/s)</th>
                          <td>{frame.velocity ? frame.velocity.stenosis_m_s.toFixed(3) : "--"}</td>
                          <td>{ref ? ref.velocity.stenosis_m_s.toFixed(3) : "--"}</td>
                        </tr>
                      </tbody>
                    </table>
                    {/* Historical machine-readable testid/format -- visually hidden. */}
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
                  <p className="ml-placeholder">Waiting for the first frame...</p>
                )}
              </div>
            )}
            {simulation.status === "idle" && (
              <p className="ml-placeholder">Start monitoring to see live patient and reference readouts.</p>
            )}
          </section>

          <MLPredictionPanel
            status={simulation.status}
            prediction={frame?.ml_prediction ?? null}
            error={simulation.error}
            modelVersion={modelVersion}
            mlAvailable={frame?.ml_available ?? true}
          />
        </aside>
      </div>

      {simulation.status !== "idle" && (
        <div className="monitor-status-band" data-testid="monitor-status-band">
          <span className="status-badge" data-status={simulation.status} data-testid="simulation-status">
            <span className="chip-dot" />
            {`Status: ${simulation.status}`}
          </span>
          <span className="status-badge" data-status={connectionLabel(simulation.status)} data-testid="connection-status">
            <span className="chip-dot" />
            {`Connection: ${connectionLabel(simulation.status)}`}
          </span>
          <span
            className="status-badge"
            data-status={frame?.ml_available === false ? "error" : frame?.ml_prediction ? "running" : "idle"}
            data-testid="ml-status-chip"
          >
            <span className="chip-dot" />
            {frame?.ml_available === false
              ? "ML: unavailable"
              : frame?.ml_prediction
                ? `ML: ${frame.ml_prediction.flow_state}`
                : "ML: warming up"}
          </span>
        </div>
      )}

      <MetricsPanel history={history} sessionMetrics={metrics} metricsError={metricsError} />

      <section aria-label="Clinical status" data-testid="clinical-status-section" className="col-stack">
        <h2 className="section-label">Clinical Status</h2>
        <PatientHeader patient={selectedPatient} />
        <ProcedureSummary procedure={selectedProcedure} />
        <VesselSummary vesselState={vesselState} />
        <MonitoringSessionSummary session={monitoringSession} />
        <EventTimeline events={events} />
      </section>

      <details className="card add-patient" data-testid="add-patient-section">
        <summary>Add patient</summary>
        <p className="card-note">
          Create a patient, procedure, vessel, lesion and stent. New records appear in the patient list above.
        </p>
        <ClinicalContextPanel onContextChange={refreshPatientList} monitoringSession={null} disabled={sessionActive} />
      </details>
    </div>
  );
}
