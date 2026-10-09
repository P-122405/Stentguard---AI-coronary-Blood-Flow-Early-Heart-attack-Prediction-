/**
 * Sprint work: assembles the Core Phase 1 clinical components
 * (`components/core/*`, built and unit-tested in an earlier phase but
 * never mounted into the app -- see `PatientHeader.tsx`'s own
 * docstring, which explicitly deferred assembly to "Core Phase 3") into
 * the actual dashboard, and owns the patient/procedure/vessel/lesion/
 * stent creation forms needed to populate that data in a demo (no
 * create endpoint existed for vessel/lesion/stent before this sprint --
 * see `backend/app/api/vessels.py`).
 *
 * SOURCE-OF-TRUTH BOUNDARY: this component owns only UI selection state
 * (which already-created patient/procedure/vessel is currently being
 * looked at) -- the patient/procedure/vessel/lesion/stent records
 * themselves live exclusively in the backend's SQLite tables (see
 * `backend/app/core/db.py`). Nothing here fabricates or caches a
 * value the backend hasn't actually returned. `onContextChange` reports
 * the ids (`patientId`/`procedureId`) `SimulationPanel` needs to create
 * a `MonitoringSession`, plus the already-resolved display objects
 * (`patient`/`procedure`/`vesselState`/`events`) it needs to render
 * the dashboard header and CLINICAL STATUS section -- it never reports
 * simulation or hemodynamic state, which this component has no
 * knowledge of at all.
 *
 * Core Phase 2H, Requirement 2 ("a Procedure must identify its
 * Vessel"): `GET /procedures/{id}/vessels` now exists, so once a
 * procedure is selected this panel offers its real recorded vessel(s)
 * in a select dropdown, alongside "create a new one" -- selecting one
 * calls the same `GET /vessels/{id}/state` the create flow already
 * uses, never a second, invented read path. A procedure with none yet
 * shows only the create form, exactly as before this endpoint existed.
 *
 * FINAL DEMONSTRATION POLISH: this component now renders ONLY the
 * interactive Clinical Context form (patient/procedure/vessel select +
 * create, lesion/stent add) -- the operator-facing setup step that
 * must stay reachable near the top of the page, above the dominant
 * vessel visualization. The five read-only summary cards it used to
 * render inline (`PatientHeader`/`ProcedureSummary`/`VesselSummary`/
 * `MonitoringSessionSummary`/`EventTimeline`) moved to `SimulationPanel`'s
 * own CLINICAL STATUS section, positioned after ML Assessment per the
 * requested dashboard reading order -- rendering the exact same,
 * already-fetched `vesselState`/`events` this component now reports
 * instead of rendering itself, never a second fetch or a duplicated
 * card. `MonitoringSessionSummary` needs no data from here at all
 * (`SimulationPanel` already owns `monitoringSession` directly); this
 * component still needs the `monitoringSession` prop only to know
 * which session's events to fetch.
 */
import { useEffect, useState } from "react";

import {
  createLesion,
  createPatient,
  createProcedure,
  createStent,
  createVessel,
  getSessionEvents,
  getVesselState,
  listPatients,
  listProceduresForPatient,
  listVesselsForProcedure,
} from "../api/coreClient";
import type { MonitoringEvent, MonitoringSession, Patient, Procedure, Vessel, VesselState } from "../api/coreTypes";
import {
  parseProgression,
  PROGRESSION_LABEL,
  PROGRESSION_MAX_DURATION_S,
  PROGRESSION_MIN_DURATION_S,
  type ProgressionShape,
} from "../progression";

export interface ClinicalSelection {
  patientId: string | null;
  procedureId: string | null;
  /** Final visualization pass: the resolved display objects for the
   * current selection (already fetched here -- never a second,
   * duplicate lookup), so `SimulationPanel` can render a prominent
   * "who is being monitored" header without re-fetching or
   * duplicating clinical state. `null` exactly when the corresponding
   * id above is `null`. */
  patient: Patient | null;
  procedure: Procedure | null;
  /** Demonstration polish: the currently-selected vessel's real,
   * already-fetched `GET /vessels/{id}/state` result (vessel + its
   * lesion(s)/stent(s)) and this session's real event history --
   * reported up so `SimulationPanel` can render the CLINICAL STATUS
   * section (Lesion/Stent/Procedure/Monitoring) in its own place in
   * the page's reading order without a second, duplicate fetch of
   * either. `vesselState` is `null` exactly when no vessel is selected
   * or created yet; `events` is `[]` before a monitoring session
   * exists or before its (real, never fabricated) event history has
   * loaded. */
  vesselState: VesselState | null;
  events: MonitoringEvent[];
}

export interface ClinicalContextPanelProps {
  /** Reports the currently-selected patient/procedure/vessel state (ids
   * and the already-resolved display objects) up to `SimulationPanel`
   * so it can create a `MonitoringSession` linked to them, render the
   * dashboard header showing who is currently being monitored, and
   * render the CLINICAL STATUS section. `patientId`/`procedureId` both
   * `null` means "no clinical context" -- starting a simulation then
   * falls back to the plain, non-clinical flow. */
  onContextChange: (context: ClinicalSelection) => void;
  /** The active `MonitoringSession`, or `null` before one exists --
   * used only to know which session's events to fetch (`SimulationPanel`
   * already owns this value directly and renders `MonitoringSessionSummary`
   * itself; this component never creates or starts a session, see
   * `SimulationPanel.tsx`'s own docstring for why that action lives
   * there, alongside the simulation Start button it's unified with). */
  monitoringSession: MonitoringSession | null;
  /** Disables every selection/creation control while a session is
   * active, mirroring `SimulationPanel`'s own scenario-selector
   * convention -- clinical context should not change mid-session. */
  disabled: boolean;
}

export function ClinicalContextPanel({ onContextChange, monitoringSession, disabled }: ClinicalContextPanelProps) {
  const [patients, setPatients] = useState<Patient[]>([]);
  const [patientsError, setPatientsError] = useState<string | null>(null);
  const [selectedPatientId, setSelectedPatientId] = useState<string>("");
  const [newPatientLabel, setNewPatientLabel] = useState("");
  const [patientBusy, setPatientBusy] = useState(false);
  const [patientFormError, setPatientFormError] = useState<string | null>(null);

  const [procedures, setProcedures] = useState<Procedure[]>([]);
  const [proceduresError, setProceduresError] = useState<string | null>(null);
  const [selectedProcedureId, setSelectedProcedureId] = useState<string>("");
  const [newProcedureType, setNewProcedureType] = useState("diagnostic_angiography");
  const [newTargetVessel, setNewTargetVessel] = useState("LAD");
  const [procedureBusy, setProcedureBusy] = useState(false);
  const [procedureFormError, setProcedureFormError] = useState<string | null>(null);

  const [vessel, setVessel] = useState<Vessel | null>(null);
  const [vesselState, setVesselState] = useState<VesselState | null>(null);
  const [existingVessels, setExistingVessels] = useState<Vessel[]>([]);
  const [vesselsError, setVesselsError] = useState<string | null>(null);
  const [newVesselName, setNewVesselName] = useState("LAD segment 1");
  const [newVesselRadiusMm, setNewVesselRadiusMm] = useState("2.0");
  const [newVesselLengthMm, setNewVesselLengthMm] = useState("40.0");
  const [vesselBusy, setVesselBusy] = useState(false);
  const [vesselFormError, setVesselFormError] = useState<string | null>(null);

  const [newLesionSeverityPct, setNewLesionSeverityPct] = useState("70");
  const [newLesionLengthMm, setNewLesionLengthMm] = useState("6.0");
  const [newStentModel, setNewStentModel] = useState("Generic DES 3.0x18mm");
  const [newStentEffectiveness, setNewStentEffectiveness] = useState("0.85");
  // Simulated progression (time-compressed, synthetic): optional; a blank
  // final effectiveness means "no progression".
  const [progressionFinal, setProgressionFinal] = useState("");
  const [progressionDuration, setProgressionDuration] = useState("180");
  const [progressionShape, setProgressionShape] = useState<ProgressionShape>("sigmoid");
  const [lesionStentBusy, setLesionStentBusy] = useState(false);
  const [lesionStentError, setLesionStentError] = useState<string | null>(null);

  const [events, setEvents] = useState<MonitoringEvent[]>([]);

  const selectedPatient = patients.find((p) => p.patient_id === selectedPatientId) ?? null;
  const selectedProcedure = procedures.find((p) => p.procedure_id === selectedProcedureId) ?? null;

  useEffect(() => {
    let cancelled = false;
    listPatients().then((result) => {
      if (cancelled) return;
      if (result.ok) setPatients(result.data.patients);
      else setPatientsError(result.error.message);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    onContextChange({
      patientId: selectedPatientId || null,
      procedureId: selectedProcedureId || null,
      patient: selectedPatient,
      procedure: selectedProcedure,
      vesselState,
      events,
    });
    // selectedPatient/selectedProcedure are derived from patients/procedures
    // + the two selected-id state values on every render, so depending on
    // the ids (already in this array) plus the two source lists covers
    // every case those derived values can actually change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedPatientId, selectedProcedureId, patients, procedures, vesselState, events, onContextChange]);

  useEffect(() => {
    setSelectedProcedureId("");
    setProcedures([]);
    setVessel(null);
    setVesselState(null);
    if (!selectedPatientId) return;
    let cancelled = false;
    listProceduresForPatient(selectedPatientId).then((result) => {
      if (cancelled) return;
      if (result.ok) setProcedures(result.data.procedures);
      else setProceduresError(result.error.message);
    });
    return () => {
      cancelled = true;
    };
  }, [selectedPatientId]);

  useEffect(() => {
    setVessel(null);
    setVesselState(null);
    setExistingVessels([]);
    if (!selectedProcedureId) return;
    let cancelled = false;
    listVesselsForProcedure(selectedProcedureId).then((result) => {
      if (cancelled) return;
      if (result.ok) setExistingVessels(result.data.vessels);
      else setVesselsError(result.error.message);
    });
    return () => {
      cancelled = true;
    };
  }, [selectedProcedureId]);

  async function handleSelectExistingVessel(vesselId: string) {
    if (!vesselId) {
      setVessel(null);
      setVesselState(null);
      return;
    }
    const selected = existingVessels.find((v) => v.vessel_id === vesselId);
    if (!selected) return;
    setVessel(selected);
    await refreshVesselState(vesselId);
  }

  useEffect(() => {
    if (!monitoringSession) {
      setEvents([]);
      return;
    }
    let cancelled = false;
    getSessionEvents(monitoringSession.session_id).then((result) => {
      if (cancelled) return;
      if (result.ok) setEvents(result.data.events);
    });
    return () => {
      cancelled = true;
    };
  }, [monitoringSession]);

  async function handleCreatePatient() {
    if (!newPatientLabel.trim()) return;
    setPatientBusy(true);
    setPatientFormError(null);
    const result = await createPatient({ label: newPatientLabel.trim() });
    setPatientBusy(false);
    if (result.ok) {
      setPatients((prev) => [...prev, result.data]);
      setSelectedPatientId(result.data.patient_id);
      setNewPatientLabel("");
    } else {
      setPatientFormError(result.error.message);
    }
  }

  async function handleCreateProcedure() {
    if (!selectedPatientId || !newProcedureType.trim() || !newTargetVessel.trim()) return;
    setProcedureBusy(true);
    setProcedureFormError(null);
    const result = await createProcedure({
      patient_id: selectedPatientId,
      procedure_type: newProcedureType.trim(),
      performed_at: new Date().toISOString(),
      target_vessel: newTargetVessel.trim(),
    });
    setProcedureBusy(false);
    if (result.ok) {
      setProcedures((prev) => [...prev, result.data]);
      setSelectedProcedureId(result.data.procedure_id);
    } else {
      setProcedureFormError(result.error.message);
    }
  }

  async function refreshVesselState(vesselId: string) {
    const result = await getVesselState(vesselId);
    if (result.ok) setVesselState(result.data);
  }

  async function handleCreateVessel() {
    if (!selectedPatientId) return;
    const radius = Number.parseFloat(newVesselRadiusMm);
    const length = Number.parseFloat(newVesselLengthMm);
    if (!newVesselName.trim() || !Number.isFinite(radius) || radius <= 0 || !Number.isFinite(length) || length <= 0) {
      setVesselFormError("Name, radius, and length are required and must be positive numbers.");
      return;
    }
    setVesselBusy(true);
    setVesselFormError(null);
    const result = await createVessel({
      patient_id: selectedPatientId,
      procedure_id: selectedProcedureId || null,
      name: newVesselName.trim(),
      baseline_radius_mm: radius,
      baseline_length_mm: length,
    });
    setVesselBusy(false);
    if (result.ok) {
      setVessel(result.data);
      if (selectedProcedureId && result.data.procedure_id === selectedProcedureId) {
        setExistingVessels((prev) => [...prev, result.data]);
      }
      await refreshVesselState(result.data.vessel_id);
    } else {
      setVesselFormError(result.error.message);
    }
  }

  async function handleAddLesion() {
    if (!vessel) return;
    const severity = Number.parseFloat(newLesionSeverityPct);
    const length = Number.parseFloat(newLesionLengthMm);
    if (!Number.isFinite(severity) || severity < 0 || severity >= 100 || !Number.isFinite(length) || length <= 0) {
      setLesionStentError("Severity must be 0-99.9% and length must be positive.");
      return;
    }
    setLesionStentBusy(true);
    setLesionStentError(null);
    const result = await createLesion(vessel.vessel_id, { severity_pct: severity, length_mm: length });
    setLesionStentBusy(false);
    if (result.ok) await refreshVesselState(vessel.vessel_id);
    else setLesionStentError(result.error.message);
  }

  async function handleAddStent() {
    if (!vessel) return;
    const effectiveness = Number.parseFloat(newStentEffectiveness);
    if (!Number.isFinite(effectiveness) || effectiveness < 0 || effectiveness > 1) {
      setLesionStentError("Effectiveness must be between 0 and 1.");
      return;
    }
    const progression = parseProgression(progressionFinal, progressionDuration, progressionShape, effectiveness);
    if (typeof progression === "string") {
      setLesionStentError(progression);
      return;
    }
    setLesionStentBusy(true);
    setLesionStentError(null);
    const result = await createStent(vessel.vessel_id, {
      model_name: newStentModel.trim() || null,
      effectiveness,
      ...progression,
    });
    setLesionStentBusy(false);
    if (result.ok) await refreshVesselState(vessel.vessel_id);
    else setLesionStentError(result.error.message);
  }

  return (
    <section aria-label="Clinical context" className="card" data-testid="clinical-context-panel">
      <div className="card-header">
        <h2>Clinical Context</h2>
      </div>

      {patientsError && <p role="alert" className="alert">Could not load patients: {patientsError}</p>}

      <div className="field-row">
        <div className="field">
          <label htmlFor="patient-select">Patient</label>
          <select
            id="patient-select"
            className="select"
            value={selectedPatientId}
            onChange={(event) => setSelectedPatientId(event.target.value)}
            disabled={disabled}
          >
            <option value="">-- select a patient --</option>
            {patients.map((patient) => (
              <option key={patient.patient_id} value={patient.patient_id}>
                {patient.label}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="new-patient-label">New patient label</label>
          <input
            id="new-patient-label"
            className="input"
            type="text"
            value={newPatientLabel}
            onChange={(event) => setNewPatientLabel(event.target.value)}
            disabled={disabled}
            placeholder="e.g. Demo Patient A"
          />
        </div>
        <button
          type="button"
          className="btn"
          onClick={handleCreatePatient}
          disabled={disabled || patientBusy || !newPatientLabel.trim()}
        >
          Create patient
        </button>
      </div>
      {patientFormError && <p role="alert" className="alert">{patientFormError}</p>}

      {selectedPatientId && (
        <>
          {proceduresError && <p role="alert" className="alert">Could not load procedures: {proceduresError}</p>}
          <div className="field-row">
            <div className="field">
              <label htmlFor="procedure-select">Procedure</label>
              <select
                id="procedure-select"
                className="select"
                value={selectedProcedureId}
                onChange={(event) => setSelectedProcedureId(event.target.value)}
                disabled={disabled}
              >
                <option value="">-- select a procedure --</option>
                {procedures.map((procedure) => (
                  <option key={procedure.procedure_id} value={procedure.procedure_id}>
                    {procedure.procedure_type} ({procedure.target_vessel})
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="new-procedure-type">New procedure type</label>
              <input
                id="new-procedure-type"
                className="input"
                type="text"
                value={newProcedureType}
                onChange={(event) => setNewProcedureType(event.target.value)}
                disabled={disabled}
              />
            </div>
            <div className="field">
              <label htmlFor="new-target-vessel">Target vessel</label>
              <input
                id="new-target-vessel"
                className="input"
                type="text"
                value={newTargetVessel}
                onChange={(event) => setNewTargetVessel(event.target.value)}
                disabled={disabled}
              />
            </div>
            <button
              type="button"
              className="btn"
              onClick={handleCreateProcedure}
              disabled={disabled || procedureBusy}
            >
              Create procedure
            </button>
          </div>
          {procedureFormError && <p role="alert" className="alert">{procedureFormError}</p>}
        </>
      )}

      {selectedPatientId && (
        <>
          {vesselsError && <p role="alert" className="alert">Could not load vessels: {vesselsError}</p>}
          {selectedProcedureId && existingVessels.length > 0 && (
            <div className="field-row">
              <div className="field">
                <label htmlFor="existing-vessel-select">Existing vessel for this procedure</label>
                <select
                  id="existing-vessel-select"
                  className="select"
                  value={vessel && existingVessels.some((v) => v.vessel_id === vessel.vessel_id) ? vessel.vessel_id : ""}
                  onChange={(event) => handleSelectExistingVessel(event.target.value)}
                  disabled={disabled}
                >
                  <option value="">-- select an existing vessel --</option>
                  {existingVessels.map((v) => (
                    <option key={v.vessel_id} value={v.vessel_id}>
                      {v.name} ({v.baseline_radius_mm} mm x {v.baseline_length_mm} mm)
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}
          <div className="field-row">
            <div className="field">
              <label htmlFor="new-vessel-name">Vessel name</label>
              <input
                id="new-vessel-name"
                className="input"
                type="text"
                value={newVesselName}
                onChange={(event) => setNewVesselName(event.target.value)}
                disabled={disabled}
              />
            </div>
            <div className="field">
              <label htmlFor="new-vessel-radius">Baseline radius (mm)</label>
              <input
                id="new-vessel-radius"
                className="input"
                type="number"
                step="0.1"
                value={newVesselRadiusMm}
                onChange={(event) => setNewVesselRadiusMm(event.target.value)}
                disabled={disabled}
              />
            </div>
            <div className="field">
              <label htmlFor="new-vessel-length">Baseline length (mm)</label>
              <input
                id="new-vessel-length"
                className="input"
                type="number"
                step="0.1"
                value={newVesselLengthMm}
                onChange={(event) => setNewVesselLengthMm(event.target.value)}
                disabled={disabled}
              />
            </div>
            <button type="button" className="btn" onClick={handleCreateVessel} disabled={disabled || vesselBusy}>
              Create vessel
            </button>
          </div>
          {vesselFormError && <p role="alert" className="alert">{vesselFormError}</p>}
        </>
      )}

      {vessel && (
        <>
          <div className="field-row">
            <div className="field">
              <label htmlFor="new-lesion-severity">Lesion severity (%)</label>
              <input
                id="new-lesion-severity"
                className="input"
                type="number"
                step="1"
                value={newLesionSeverityPct}
                onChange={(event) => setNewLesionSeverityPct(event.target.value)}
                disabled={disabled}
              />
            </div>
            <div className="field">
              <label htmlFor="new-lesion-length">Lesion length (mm)</label>
              <input
                id="new-lesion-length"
                className="input"
                type="number"
                step="0.5"
                value={newLesionLengthMm}
                onChange={(event) => setNewLesionLengthMm(event.target.value)}
                disabled={disabled}
              />
            </div>
            <button
              type="button"
              className="btn"
              onClick={handleAddLesion}
              disabled={disabled || lesionStentBusy}
            >
              Add lesion
            </button>
          </div>
          <div className="field-row">
            <div className="field">
              <label htmlFor="new-stent-model">Stent model (free text)</label>
              <input
                id="new-stent-model"
                className="input"
                type="text"
                value={newStentModel}
                onChange={(event) => setNewStentModel(event.target.value)}
                disabled={disabled}
              />
            </div>
            <div className="field">
              <label htmlFor="new-stent-effectiveness">Effectiveness (0-1)</label>
              <input
                id="new-stent-effectiveness"
                className="input"
                type="number"
                step="0.05"
                min="0"
                max="1"
                value={newStentEffectiveness}
                onChange={(event) => setNewStentEffectiveness(event.target.value)}
                disabled={disabled}
              />
            </div>
            <button type="button" className="btn" onClick={handleAddStent} disabled={disabled || lesionStentBusy}>
              Add stent
            </button>
          </div>
          <details className="progression-section" data-testid="progression-section">
            <summary>{PROGRESSION_LABEL}</summary>
            <p className="card-note">
              Optional. The stent&apos;s effectiveness declines from the value above to a final value over the given
              number of seconds of monitoring -- a prescribed, time-compressed synthetic schedule, not a model of how
              fast real restenosis happens. Leave the final effectiveness empty for no progression.
            </p>
            <div className="field-row">
              <div className="field">
                <label htmlFor="new-stent-progression-final">Final effectiveness (0-1)</label>
                <input
                  id="new-stent-progression-final"
                  className="input"
                  type="number"
                  step="0.05"
                  min="0"
                  max="1"
                  value={progressionFinal}
                  onChange={(event) => setProgressionFinal(event.target.value)}
                  disabled={disabled}
                />
              </div>
              <div className="field">
                <label htmlFor="new-stent-progression-duration">
                  Duration (s, {PROGRESSION_MIN_DURATION_S}-{PROGRESSION_MAX_DURATION_S})
                </label>
                <input
                  id="new-stent-progression-duration"
                  className="input"
                  type="number"
                  step="10"
                  min={PROGRESSION_MIN_DURATION_S}
                  max={PROGRESSION_MAX_DURATION_S}
                  value={progressionDuration}
                  onChange={(event) => setProgressionDuration(event.target.value)}
                  disabled={disabled}
                />
              </div>
              <div className="field">
                <label htmlFor="new-stent-progression-shape">Shape</label>
                <select
                  id="new-stent-progression-shape"
                  className="select"
                  value={progressionShape}
                  onChange={(event) => setProgressionShape(event.target.value as ProgressionShape)}
                  disabled={disabled}
                >
                  <option value="sigmoid">sigmoid</option>
                  <option value="linear">linear</option>
                </select>
              </div>
            </div>
          </details>
          {lesionStentError && <p role="alert" className="alert">{lesionStentError}</p>}
        </>
      )}
    </section>
  );
}
