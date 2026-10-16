/**
 * The monitoring dashboard (monitoring redesign): a continuous monitor
 * for stented patients, compared live against a healthy reference of the
 * same vessel.
 *
 * TWO VIEWS. The patient list view (`PatientList`, fed by
 * `GET /monitoring/patient-overview`) is the entry point. Clicking a patient card opens that patient's analysis view and,
 * when the patient has a vessel with a deployed stent, starts monitoring
 * immediately: a `MonitoringSession` is created for the vessel
 * (`vessel_id`, never a scenario id) and started -- which starts the
 * linked simulation session server-side -- and the view attaches to its
 * WebSocket stream via `useSimulation().startExisting`. A patient that
 * cannot be monitored opens with the backend's reason and Start disabled.
 * The analysis runs continuously until Stop (or until the page/socket
 * goes away, which the backend also treats as stop); "All patients"
 * stops it and returns to the list.
 *
 * WHAT THE ANALYSIS VIEW SHOWS: the stented patient and the "Healthy
 * reference (simulated)" side by side -- two equal columns, each with its
 * vessel (`VesselCanvas` x2 at one shared scale) and its live readings --
 * then the Comparison panel (backend `frame.comparison` block, status,
 * running clock) beside the ML panel, and the metrics charts with patient
 * (solid) and reference (dashed) lines on the same axes, over a rolling
 * `MAX_HISTORY_POINTS` window, plus the patient / reference / difference
 * session-metrics table. The reference is a simulated comparator -- the
 * same vessel with 0% stenosis and no stent -- never a real patient, and
 * is labelled that way everywhere.
 *
 * There is no scenario dropdown, and the frontend no longer has the
 * preset-scenario start path it used. The backend's preset scenarios,
 * `/scenarios` routes and registry still exist (dataset generation,
 * backend tests and the documented curl flow depend on them).
 *
 * Every hemodynamic or comparison value rendered here is read from the
 * stream as-is -- this component computes no physics and no comparison
 * metric of its own.
 */
import { useEffect, useMemo, useState } from "react";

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
import { useSessionTrace } from "../hooks/useSessionTrace";
import { AlertBanner } from "./AlertBanner";
import { useSimulation } from "../hooks/useSimulation";
import { ComparisonPanel, formatElapsed, STATUS_TONE, StatusIcon } from "./ComparisonPanel";
import { EventTimeline } from "./core/EventTimeline";
import { MonitoringSessionSummary } from "./core/MonitoringSessionSummary";
import { PatientHeader } from "./core/PatientHeader";
import { ProcedureSummary } from "./core/ProcedureSummary";
import { VesselSummary } from "./core/VesselSummary";
import { MetricsPanel } from "./MetricsPanel";
import { MLPredictionPanel } from "./MLPredictionPanel";
import { PatientList } from "./PatientList";
import { VesselCanvas, type FlowAnimationState, type VesselAnnotation } from "./VesselCanvas";
import type { WardAttachRequest } from "./ward/WardView";

export interface SimulationPanelProps {
  /** Set when a ward tile is opened: this patient is shown attached to the ward's running session. */
  attachRequest?: WardAttachRequest | null;
  /** Called once the attach request has been taken, so the parent can clear it. */
  onAttachHandled?: () => void;
}

export const REFERENCE_LABEL = "Healthy reference (simulated)";

const ACTIVE_STATUSES = new Set(["connecting", "running", "paused", "stopping"]);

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

const MORE_DETAIL_KEY = "stentguard.moreDetail";
const BLOOD_FLOW_KEY = "stentguard.bloodFlow";

/** The blood-flow overlay is on by default; a choice made this session wins. */
function readBloodFlowDefault(): boolean {
  try {
    return window.sessionStorage.getItem(BLOOD_FLOW_KEY) !== "off";
  } catch {
    return true;
  }
}

function rememberBloodFlow(on: boolean): void {
  try {
    window.sessionStorage.setItem(BLOOD_FLOW_KEY, on ? "on" : "off");
  } catch {
    // Not remembered; the choice still applies for this page load.
  }
}

/** Open by default only on wide screens; a choice made this session wins. */
function readMoreDetailDefault(): boolean {
  try {
    const stored = window.sessionStorage.getItem(MORE_DETAIL_KEY);
    if (stored === "open") return true;
    if (stored === "closed") return false;
  } catch {
    // Storage unavailable: fall back to the width default.
  }
  return window.innerWidth >= 1920;
}

function rememberMoreDetail(open: boolean, setOpen: (value: boolean) => void): void {
  setOpen(open);
  try {
    window.sessionStorage.setItem(MORE_DETAIL_KEY, open ? "open" : "closed");
  } catch {
    // Not remembered; the choice still applies for this page load.
  }
}

export function SimulationPanel({ attachRequest = null, onAttachHandled }: SimulationPanelProps = {}) {
  const [patients, setPatients] = useState<PatientOverviewEntry[]>([]);
  const [patientsLoading, setPatientsLoading] = useState(true);
  const [patientsError, setPatientsError] = useState<string | null>(null);

  const [selectedEntry, setSelectedEntry] = useState<PatientOverviewEntry | null>(null);
  const [selectedPatient, setSelectedPatient] = useState<Patient | null>(null);
  const [selectedProcedure, setSelectedProcedure] = useState<Procedure | null>(null);
  const [vesselState, setVesselState] = useState<VesselState | null>(null);
  const [events, setEvents] = useState<MonitoringEvent[]>([]);

  const [monitoringSession, setMonitoringSession] = useState<MonitoringSession | null>(null);
  const [startError, setStartError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [patientsVersion, setPatientsVersion] = useState(0);
  const [patientReloadKey, setPatientReloadKey] = useState(0);
  const [patientNotFound, setPatientNotFound] = useState(false);
  const [starting, setStarting] = useState(false);
  // True while this view is attached to a session the ward owns: leaving detaches, and stop/pause belong to the ward.
  const [wardAttached, setWardAttached] = useState(false);
  const [analysisOpen, setAnalysisOpen] = useState(false);
  const [modelVersion, setModelVersion] = useState<string | null>(null);
  const [moreDetailOpen, setMoreDetailOpen] = useState<boolean>(() => readMoreDetailDefault());
  const [bloodFlowOn, setBloodFlowOn] = useState<boolean>(() => readBloodFlowDefault());

  const simulation = useSimulation();
  const { history, metrics, metricsError } = useMetricsHistory(simulation.sessionId, simulation.latestFrame);
  // Whole-session trace: deviation/narrowing charts and the live alerts.
  const trace = useSessionTrace(simulation.sessionId, simulation.latestFrame);
  const [dismissedAlerts, setDismissedAlerts] = useState<ReadonlySet<string>>(new Set());
  useEffect(() => setDismissedAlerts(new Set()), [simulation.sessionId]);

  const sessionActive = ACTIVE_STATUSES.has(simulation.status);
  const busy = sessionActive || starting;
  const frame = simulation.latestFrame;
  const referenceFrame = useMemo(() => referenceAsFrame(frame), [frame]);
  // Particles move only while the session runs, freeze when paused, and are absent otherwise.
  const vesselFlowState: FlowAnimationState = !bloodFlowOn
    ? "off"
    : simulation.status === "running"
      ? "running"
      : simulation.status === "paused"
        ? "paused"
        : "off";
  const sharedViewPoints = useMemo(
    () => [...(frame?.vessel_geometry?.points ?? []), ...(frame?.reference?.vessel_geometry?.points ?? [])],
    [frame?.vessel_geometry, frame?.reference?.vessel_geometry]
  );
  // Comparison view: backend summary values annotated on each vessel.
  const summary = frame?.comparison?.summary ?? null;
  const patientDiameter = summary?.patient_min_lumen_diameter_mm ?? null;
  const patientNarrowing = summary?.patient_stenosis_pct ?? null;
  const referenceDiameter = summary?.reference_min_lumen_diameter_mm ?? null;
  const patientAnnotation = useMemo<VesselAnnotation | null>(
    () => (patientDiameter === null ? null : { minLumenDiameterMm: patientDiameter, narrowingPct: patientNarrowing }),
    [patientDiameter, patientNarrowing]
  );
  const referenceAnnotation = useMemo<VesselAnnotation | null>(
    () => (referenceDiameter === null ? null : { minLumenDiameterMm: referenceDiameter, narrowingPct: null }),
    [referenceDiameter]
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

  // The patient list: loaded on mount.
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
  }, [patientsVersion]);


  // Selecting a patient loads the records the CLINICAL STATUS section
  // shows -- the patient, their procedure, and their vessel's state.
  useEffect(() => {
    setSelectedPatient(null);
    setSelectedProcedure(null);
    setVesselState(null);
    if (!selectedEntry) return;
    let cancelled = false;
    setPatientNotFound(false);
    getPatient(selectedEntry.patient_id).then((result) => {
      if (cancelled) return;
      if (result.ok) setSelectedPatient(result.data);
      else if (result.error.status === 404) setPatientNotFound(true);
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
  }, [selectedEntry?.patient_id, selectedEntry?.procedure_id, selectedEntry?.vessel_id, patientReloadKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // Event history: re-read when the session changes and whenever the
  // stream reports a new comparison status or ML class (the two things
  // that write events server-side).
  const comparisonStatus = frame?.comparison?.status ?? null;
  const mlFlowState = frame?.ml_prediction?.flow_state ?? null;
  // The backend writes a trend_warning when the estimate to the next
  // threshold first drops below 30 s; re-read the events then too.
  const trendSeconds = frame?.comparison?.trend?.seconds_to_next_threshold ?? null;
  const trendWarningThreshold =
    trendSeconds !== null && trendSeconds < 30 ? (frame?.comparison?.trend?.next_threshold ?? null) : null;
  useEffect(() => {
    if (!monitoringSession) {
      setEvents([]);
      return;
    }
    let cancelled = false;
    const load = () =>
      getSessionEvents(monitoringSession.session_id).then((result) => {
        if (!cancelled && result.ok) setEvents(result.data.events);
      });
    void load();
    // The server records an event just after sending the frame that
    // caused it, so read once more shortly after.
    const again = setTimeout(() => void load(), 1000);
    return () => {
      cancelled = true;
      clearTimeout(again);
    };
  }, [monitoringSession, comparisonStatus, mlFlowState, trendWarningThreshold]);

  // Clicking a card opens that patient's analysis view and, when the
  // patient can be monitored, starts monitoring straight away. Ignored
  // while a session is starting, running or stopping.
  function handleSelect(entry: PatientOverviewEntry) {
    if (busy) return;
    setStartError(null);
    setMonitoringSession(null);
    setSelectedEntry(entry);
    setAnalysisOpen(true);
    window.scrollTo({ top: 0 });
    if (entry.monitorable && entry.vessel_id) void startMonitoringFor(entry);
  }

  // Back to the patient list: stops a running analysis first (the
  // reconciliation effect below then stops the MonitoringSession too).
  function handleBack() {
    if (starting) return;
    if (sessionActive) {
      // A ward-owned session keeps running for the ward: this viewer only leaves.
      if (wardAttached) simulation.detach();
      else simulation.stop();
    }
    setWardAttached(false);
    setAnalysisOpen(false);
    setSelectedEntry(null);
    setStartError(null);
  }

  let startBlockedReason: string | null = null;
  if (!selectedEntry) startBlockedReason = "Select a patient from the list to start monitoring.";
  else if (!selectedEntry.monitorable) startBlockedReason = selectedEntry.not_monitorable_reason;

  function handleStart() {
    if (selectedEntry) void startMonitoringFor(selectedEntry);
  }

  function handleStop() {
    setNotice("Monitoring stopped.");
    simulation.stop();
  }

  // Success notices (start, stop) clear on their own; error alerts stay until resolved.
  useEffect(() => {
    if (notice === null) return;
    const timer = window.setTimeout(() => setNotice(null), 4000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  function reloadPatients() {
    setPatientsVersion((v) => v + 1);
  }

  async function startMonitoringFor(entry: PatientOverviewEntry) {
    if (!entry.monitorable || !entry.vessel_id || sessionActive || starting) return;
    setStartError(null);
    setNotice(null);
    setMonitoringSession(null);
    setWardAttached(false);
    setStarting(true);

    const created = await createMonitoringSession({
      patient_id: entry.patient_id,
      procedure_id: entry.procedure_id,
      vessel_id: entry.vessel_id,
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
    setNotice(`Monitoring started for ${entry.label}.`);
    simulation.startExisting(
      started.data.simulation_session_id,
      `Clinical: ${entry.vessel_name ?? "vessel"}`,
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
    if (wardAttached) {
      // The ward owns this session: re-read its record, never stop it from this view.
      getMonitoringSession(sessionId).then((fresh) => {
        if (fresh.ok) setMonitoringSession(fresh.data);
      });
      return;
    }
    stopMonitoringSession(sessionId).then((result) => {
      if (result.ok) {
        setMonitoringSession(result.data);
        return;
      }
      getMonitoringSession(sessionId).then((fresh) => {
        if (fresh.ok) setMonitoringSession(fresh.data);
      });
    });
  }, [simulation.status, monitoringSession, wardAttached]);

  // A ward tile was opened: show that patient and attach to the ward's running session.
  // The ward owns the session, so this view only subscribes; leaving detaches (see handleBack).
  useEffect(() => {
    if (!attachRequest) return;
    if (sessionActive || starting) {
      setStartError("Stop the current analysis before opening a ward patient.");
      onAttachHandled?.();
      return;
    }
    const entry = patients.find((p) => p.patient_id === attachRequest.patientId);
    if (!entry) {
      if (!patientsLoading) {
        setStartError("That patient is not in the patient list. Reload the page and try again.");
        onAttachHandled?.();
      }
      return;
    }
    setStartError(null);
    setNotice(null);
    setSelectedEntry(entry);
    setAnalysisOpen(true);
    setWardAttached(true);
    setMonitoringSession(null);
    window.scrollTo({ top: 0 });
    void getMonitoringSession(attachRequest.monitoringSessionId).then((result) => {
      if (result.ok) setMonitoringSession(result.data);
    });
    simulation.startExisting(
      attachRequest.simulationSessionId,
      `Ward: ${entry.vessel_name ?? "vessel"}`,
      `/simulation/${attachRequest.simulationSessionId}/stream`
    );
    setNotice(`Attached to ward monitoring for ${entry.label}.`);
    onAttachHandled?.();
    // Runs once per request; the simulation hook is read from the same render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attachRequest, patients, patientsLoading]);

  const comparison = frame?.comparison ?? null;
  const view = analysisOpen && selectedEntry ? "analysis" : "patients";

  const headerStatus = comparison?.status ?? selectedEntry?.comparison_status ?? null;
  const headerStatusTone = headerStatus ? STATUS_TONE[headerStatus] : "neutral";
  const stentSummary = selectedEntry
    ? [
        selectedEntry.stent_model ?? "No stent",
        selectedEntry.stent_effectiveness !== null ? `effectiveness ${selectedEntry.stent_effectiveness.toFixed(2)}` : null,
        selectedEntry.residual_stenosis_pct !== null
          ? `narrowing after stent ${selectedEntry.residual_stenosis_pct.toFixed(0)}%`
          : null,
      ]
        .filter(Boolean)
        .join(" · ")
    : null;

  const header = (
    <section className="monitor-header card" aria-label="Currently monitoring" data-testid="monitor-header">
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
            {wardAttached && (
              <span className="monitor-header-procedure" data-testid="monitor-header-ward-note">
                Monitored by the ward. Stop and pause are controlled from the Ward view. Leaving this view keeps the ward running.
              </span>
            )}
            <span className="monitor-header-stent" data-testid="monitor-header-stent">
              {stentSummary}
            </span>
          </>
        ) : (
          <span className="monitor-header-eyebrow" data-testid="monitor-header-no-patient">
            No patient selected -- click a patient below to open their analysis
          </span>
        )}
      </div>

      <div className="monitor-header-status-group">
        <span className="header-status" data-tone={headerStatusTone} data-testid="monitor-header-status">
          {simulation.status === "connecting" || starting ? (
            <>
              <span className="spinner" aria-hidden="true" />
              Connecting...
            </>
          ) : headerStatus ? (
            <>
              <StatusIcon status={headerStatus} />{" "}
              {headerStatus}
            </>
          ) : (
            "Not monitoring yet"
          )}
        </span>
        <span className="header-clock" role="timer" data-testid="monitor-header-clock" aria-label="Elapsed monitoring time">
          {frame?.t === undefined || frame?.t === null ? "--:--" : formatElapsed(frame.t)}
        </span>
      </div>

      <div className="monitor-header-actions">
        {view === "analysis" && (
          <>
            <button type="button" className="btn" onClick={handleBack} disabled={starting} data-testid="back-to-patients">
              &larr; All patients
            </button>
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleStart}
              disabled={startBlockedReason !== null || sessionActive || starting}
              title={startBlockedReason ?? undefined}
            >
              Start Monitoring
            </button>
            <button
              type="button"
              className="btn btn-danger"
              onClick={handleStop}
              disabled={simulation.sessionId === null || simulation.status === "stopping" || wardAttached}
              title={wardAttached ? "The ward owns this session. Stop it from the Ward view." : undefined}
            >
              Stop
            </button>
            <button
              type="button"
              className="btn"
              onClick={simulation.pause}
              disabled={simulation.status !== "running" || wardAttached}
              title={wardAttached ? "The ward owns this session. Pause it from the Ward view." : undefined}
            >
              Pause
            </button>
            <button
              type="button"
              className="btn"
              onClick={simulation.resume}
              disabled={simulation.status !== "paused" || wardAttached}
              title={wardAttached ? "The ward owns this session. Resume it from the Ward view." : undefined}
            >
              Resume
            </button>
          </>
        )}
        {monitoringSession && (
          <span className="status-badge" data-status={monitoringSession.status} data-testid="monitor-header-monitoring-status">
            <span className="chip-dot" />
            {`${monitoringSession.status.charAt(0).toUpperCase()}${monitoringSession.status.slice(1)}`}
          </span>
        )}
      </div>
    </section>
  );

  if (view === "patients") {
    return (
      <div className="monitor-shell" data-testid="patients-view">
        <PatientList
          patients={patients}
          loading={patientsLoading}
          error={patientsError}
          selectedPatientId={selectedEntry?.patient_id ?? null}
          onSelect={handleSelect}
          onRetry={reloadPatients}
          disabled={busy}
        />
      </div>
    );
  }

  return (
    <div className="monitor-shell" data-testid="analysis-view">
      {header}
      <AlertBanner
        changes={trace.statusChanges}
        dismissed={dismissedAlerts}
        onDismiss={(key) => setDismissedAlerts((current) => new Set([...current, key]))}
      />

      {(startBlockedReason !== null && !sessionActive) ||
      simulation.error ||
      startError ||
      notice ||
      patientNotFound ||
      starting ||
      sessionActive ? (
        <div className="analysis-messages">
          {notice && (
            <p role="status" className="inline-notice" data-testid="action-notice">
              {notice}
            </p>
          )}
          {startBlockedReason && !sessionActive && (
            <p className="start-blocked" data-testid="start-blocked-reason">
              {startBlockedReason}
            </p>
          )}
          {starting && (
            <p className="start-blocked" data-testid="action-reason">
              Starting monitoring. Start and Stop are unavailable until this finishes.
            </p>
          )}
          {!starting && sessionActive && (
            <p className="start-blocked" data-testid="action-reason">
              {simulation.status === "stopping"
                ? "Stopping monitoring. Stop is unavailable until this finishes."
                : "Monitoring is running. Stop it before starting again."}
            </p>
          )}
          {patientNotFound && (
            <div role="alert" className="alert state-message" data-testid="patient-not-found">
              <span>Patient not found. It may have been removed from the database.</span>
              <button type="button" className="btn" onClick={() => setPatientReloadKey((k) => k + 1)} data-testid="patient-retry">
                Retry
              </button>
            </div>
          )}
          {simulation.error && (
            <div role="alert" className="alert state-message" data-testid="stream-error">
              <span>{simulation.error}</span>
              {simulation.status === "error" && selectedEntry?.monitorable && (
                <button type="button" className="btn btn-primary" onClick={handleStart} disabled={starting} data-testid="reconnect">
                  Reconnect
                </button>
              )}
            </div>
          )}
          {startError && (
            <div role="alert" className="alert state-message" data-testid="start-error">
              <span>{startError}</span>
              {selectedEntry?.monitorable && (
                <button type="button" className="btn" onClick={handleStart} disabled={starting} data-testid="start-retry">
                  Retry
                </button>
              )}
            </div>
          )}
        </div>
      ) : null}

      {history.length === 0 && <MetricsPanel history={history} sessionMetrics={metrics} metricsError={metricsError} trace={trace} />}

      <div className="main-row">
        <div className="main-row-chart">
          <MetricsPanel
            history={history}
            sessionMetrics={metrics}
            metricsError={metricsError}
            trace={trace}
            charts={["deviation"]}
            heading="Deviation from healthy"
          />
        </div>

        <section className="card vessel-card" aria-label="Stented patient vs healthy reference" data-testid="side-by-side">
          <div className="card-header">
            <h2>Stented patient vs healthy reference</h2>
            <button
              type="button"
              className="btn"
              aria-pressed={bloodFlowOn}
              data-testid="blood-flow-toggle"
              onClick={() => {
                const next = !bloodFlowOn;
                rememberBloodFlow(next);
                setBloodFlowOn(next);
              }}
            >
              {bloodFlowOn ? "Hide blood flow" : "Show blood flow"}
            </button>
          </div>
          <p className="card-note">
            The same vessel twice, drawn at one shared scale. The stented patient is above; the healthy reference is below.
          </p>
          <div className="side-by-side-stack">
            <div className="side-column" data-testid="patient-column">
              {comparison?.progression && (
                <p className="vessel-progression" data-testid="vessel-progression-label">
                  {comparison.progression.label}: narrowing {comparison.progression.residual_stenosis_pct.toFixed(1)}%
                  {comparison.progression.active ? " and tightening" : " (final value, holding)"}
                </p>
              )}
              <VesselCanvas
                frame={frame}
                stentPresent={frame?.vessel_geometry?.stent_present ?? null}
                title={`Stented patient -- ${selectedEntry?.label ?? ""}`}
                viewPoints={sharedViewPoints}
                annotation={patientAnnotation}
                showFlowStateIndicator={false}
                flowState={vesselFlowState}
              />
            </div>
            <div className="side-column" data-testid="reference-column">
              <VesselCanvas
                frame={referenceFrame}
                stentPresent={referenceFrame ? false : null}
                title={REFERENCE_LABEL}
                testId="reference-vessel-canvas"
                viewPoints={sharedViewPoints}
                showFlowStateIndicator={false}
                flowState={vesselFlowState}
                annotation={referenceAnnotation}
              />
            </div>
          </div>
        </section>
      </div>

      <div className="chart-row">
        <MetricsPanel
          history={history}
          sessionMetrics={metrics}
          metricsError={metricsError}
          trace={trace}
          charts={["pressure-drop"]}
          heading="Pressure drop across the vessel"
        />
        <MetricsPanel
          history={history}
          sessionMetrics={metrics}
          metricsError={metricsError}
          trace={trace}
          charts={["velocity"]}
          heading="Velocity at the narrowing"
        />
      </div>

      <div className="analysis-row">
        <ComparisonPanel comparison={comparison} active={sessionActive} />
        <MLPredictionPanel
          status={simulation.status}
          prediction={frame?.ml_prediction ?? null}
          error={simulation.error}
          modelVersion={modelVersion}
          mlAvailable={frame?.ml_available ?? true}
        />
      </div>

      <details
        className="more-detail"
        data-testid="more-detail"
        open={moreDetailOpen}
        onToggle={(event) => rememberMoreDetail(event.currentTarget.open, setMoreDetailOpen)}
      >
        <summary>More detail</summary>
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
        <MetricsPanel
          history={history}
          sessionMetrics={metrics}
          metricsError={metricsError}
          trace={trace}
          charts={["pressure", "flow", "narrowing"]}
          heading="Absolute pressure, flow and narrowing over time"
        />
        <MetricsPanel
          history={history}
          sessionMetrics={metrics}
          metricsError={metricsError}
          trace={trace}
          charts={["table"]}
          heading="Session metrics"
        />
        <div data-testid="event-timeline-section">
          <EventTimeline events={events} />
        </div>
      </details>

      {simulation.status !== "idle" && (
        <div role="group" aria-label="Live stream" data-testid="stream-status">
          {frame ? (
            /* Historical machine-readable testid/format -- visually hidden. */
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
          ) : (
            <p className="ml-placeholder">Waiting for the first frame...</p>
          )}
        </div>
      )}

      <section aria-label="Clinical status" data-testid="clinical-status-section" className="col-stack">
        <h2 className="section-label">Clinical Status</h2>
        <PatientHeader patient={selectedPatient} />
        <ProcedureSummary procedure={selectedProcedure} />
        <VesselSummary vesselState={vesselState} />
        <MonitoringSessionSummary session={monitoringSession} />
      </section>
    </div>
  );
}
