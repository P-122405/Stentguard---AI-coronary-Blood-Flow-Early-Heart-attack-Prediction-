/**
 * Tests for `ClinicalContextPanel` (sprint work): proves the patient ->
 * procedure -> vessel -> lesion/stent creation flow actually reaches
 * the real backend endpoints (mocked at the `fetch` boundary, matching
 * `SimulationPanel.test.tsx`'s own convention) and that selection state
 * is reported up via `onContextChange`.
 */
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ClinicalContextPanel } from "./ClinicalContextPanel";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

const PATIENT = { patient_id: "p1", label: "Demo Patient A", age_years: null, sex: null, notes: null, created_at: "t", updated_at: "t" };
const PROCEDURE = {
  procedure_id: "proc1",
  patient_id: "p1",
  procedure_type: "diagnostic_angiography",
  performed_at: "2026-09-01T10:00:00Z",
  target_vessel: "LAD",
  status: "planned",
  notes: null,
  created_at: "t",
  updated_at: "t",
};
const VESSEL = {
  vessel_id: "v1",
  patient_id: "p1",
  procedure_id: "proc1",
  name: "LAD segment 1",
  vessel_type: null,
  baseline_radius_mm: 2.0,
  baseline_length_mm: 40.0,
  created_at: "t",
  updated_at: "t",
};

describe("ClinicalContextPanel", () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  let onContextChange: ReturnType<typeof vi.fn>;

  /** Keys are `"METHOD /path/suffix"` -- matched by exact method plus
   * `url.endsWith(suffix)` (never a fake substring wildcard). */
  function stubFetch(handlers: Partial<Record<string, () => Response | Promise<Response>>>) {
    fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = (init?.method ?? "GET").toUpperCase();
      for (const [key, handler] of Object.entries(handlers)) {
        const spaceIndex = key.indexOf(" ");
        const wantMethod = key.slice(0, spaceIndex);
        const suffix = key.slice(spaceIndex + 1);
        if (method === wantMethod && url.endsWith(suffix) && handler) return Promise.resolve(handler());
      }
      return Promise.reject(new Error(`unexpected fetch in test: ${method} ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);
  }

  beforeEach(() => {
    onContextChange = vi.fn();
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("loads and lists existing patients on mount", async () => {
    stubFetch({ "GET /patients": () => jsonResponse({ patients: [PATIENT] }) });
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={null} disabled={false} />);

    await waitFor(() => expect(screen.getByRole("option", { name: "Demo Patient A" })).toBeTruthy());
  });

  it("shows an alert if loading patients fails, without crashing", async () => {
    stubFetch({ "GET /patients": () => jsonResponse({ detail: "boom" }, 500) });
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={null} disabled={false} />);

    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/Could not load patients/));
  });

  it("creates a patient and reports it as the selected context", async () => {
    stubFetch({
      "GET /patients": () => jsonResponse({ patients: [] }),
      "POST /patients": () => jsonResponse(PATIENT),
      "GET /patients/p1/procedures": () => jsonResponse({ procedures: [] }),
    });
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={null} disabled={false} />);
    await waitFor(() => expect(screen.getByLabelText("New patient label")).toBeTruthy());

    fireEvent.change(screen.getByLabelText("New patient label"), { target: { value: "Demo Patient A" } });
    fireEvent.click(screen.getByRole("button", { name: "Create patient" }));

    await waitFor(() =>
      expect(onContextChange).toHaveBeenLastCalledWith({
        patientId: "p1",
        procedureId: null,
        patient: PATIENT,
        procedure: null,
        vesselState: null,
        events: [],
      })
    );
  });

  it("selecting a patient loads their procedures, and creating one reports the new context", async () => {
    stubFetch({
      "GET /patients": () => jsonResponse({ patients: [PATIENT] }),
      "GET /patients/p1/procedures": () => jsonResponse({ procedures: [] }),
      "POST /procedures": () => jsonResponse(PROCEDURE),
      "GET /procedures/proc1/vessels": () => jsonResponse({ vessels: [] }),
    });
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={null} disabled={false} />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Demo Patient A" })).toBeTruthy());

    fireEvent.change(screen.getByLabelText("Patient", { selector: "select" }), { target: { value: "p1" } });
    await waitFor(() =>
      expect(onContextChange).toHaveBeenLastCalledWith({
        patientId: "p1",
        procedureId: null,
        patient: PATIENT,
        procedure: null,
        vesselState: null,
        events: [],
      })
    );

    fireEvent.click(screen.getByRole("button", { name: "Create procedure" }));
    await waitFor(() =>
      expect(onContextChange).toHaveBeenLastCalledWith({
        patientId: "p1",
        procedureId: "proc1",
        patient: PATIENT,
        procedure: PROCEDURE,
        vesselState: null,
        events: [],
      })
    );
  });

  it("lists real existing vessels for the selected procedure and can select one instead of creating a new one", async () => {
    const existingVessel = { ...VESSEL, vessel_id: "v-existing", name: "RCA prior" };
    stubFetch({
      "GET /patients": () => jsonResponse({ patients: [PATIENT] }),
      "GET /patients/p1/procedures": () => jsonResponse({ procedures: [PROCEDURE] }),
      "GET /procedures/proc1/vessels": () => jsonResponse({ vessels: [existingVessel] }),
      "GET /vessels/v-existing/state": () => jsonResponse({ vessel: existingVessel, lesions: [], stents: [] }),
    });
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={null} disabled={false} />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Demo Patient A" })).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Patient", { selector: "select" }), { target: { value: "p1" } });
    await waitFor(() => expect(screen.getByRole("option", { name: /diagnostic_angiography/ })).toBeTruthy());

    fireEvent.change(screen.getByLabelText("Procedure", { selector: "select" }), { target: { value: "proc1" } });

    await waitFor(() => expect(screen.getByLabelText("Existing vessel for this procedure")).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Existing vessel for this procedure"), { target: { value: "v-existing" } });

    await waitFor(() =>
      expect(onContextChange).toHaveBeenLastCalledWith(
        expect.objectContaining({ vesselState: { vessel: existingVessel, lesions: [], stents: [] } })
      )
    );
  });

  it("shows no existing-vessel selector for a procedure with none recorded", async () => {
    stubFetch({
      "GET /patients": () => jsonResponse({ patients: [PATIENT] }),
      "GET /patients/p1/procedures": () => jsonResponse({ procedures: [PROCEDURE] }),
      "GET /procedures/proc1/vessels": () => jsonResponse({ vessels: [] }),
    });
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={null} disabled={false} />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Demo Patient A" })).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Patient", { selector: "select" }), { target: { value: "p1" } });
    await waitFor(() => expect(screen.getByRole("option", { name: /diagnostic_angiography/ })).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Procedure", { selector: "select" }), { target: { value: "proc1" } });

    await waitFor(() => expect(screen.getByLabelText("Vessel name")).toBeTruthy());
    expect(screen.queryByLabelText("Existing vessel for this procedure")).toBeNull();
  });

  it("creates a vessel and reports its real vessel state once created", async () => {
    stubFetch({
      "GET /patients": () => jsonResponse({ patients: [PATIENT] }),
      "GET /patients/p1/procedures": () => jsonResponse({ procedures: [PROCEDURE] }),
      "POST /vessels": () => jsonResponse(VESSEL),
      "GET /vessels/v1/state": () => jsonResponse({ vessel: VESSEL, lesions: [], stents: [] }),
    });
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={null} disabled={false} />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Demo Patient A" })).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Patient", { selector: "select" }), { target: { value: "p1" } });

    await waitFor(() => expect(screen.getByLabelText("Vessel name")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Create vessel" }));

    await waitFor(() =>
      expect(onContextChange).toHaveBeenLastCalledWith(
        expect.objectContaining({ vesselState: { vessel: VESSEL, lesions: [], stents: [] } })
      )
    );
  });

  it("adding a lesion reports the vessel state with the real recorded severity", async () => {
    const lesion = { lesion_id: "l1", vessel_id: "v1", location_frac: null, severity_pct: 70, length_mm: 6, created_at: "t", updated_at: "t" };
    stubFetch({
      "GET /patients": () => jsonResponse({ patients: [PATIENT] }),
      "GET /patients/p1/procedures": () => jsonResponse({ procedures: [] }),
      "POST /vessels": () => jsonResponse(VESSEL),
      "POST /vessels/v1/lesions": () => jsonResponse(lesion),
      "GET /vessels/v1/state": () => jsonResponse({ vessel: VESSEL, lesions: [lesion], stents: [] }),
    });
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={null} disabled={false} />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Demo Patient A" })).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Patient", { selector: "select" }), { target: { value: "p1" } });
    await waitFor(() => expect(screen.getByLabelText("Vessel name")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Create vessel" }));
    await waitFor(() =>
      expect(onContextChange).toHaveBeenLastCalledWith(expect.objectContaining({ vesselState: expect.anything() }))
    );

    fireEvent.click(screen.getByRole("button", { name: "Add lesion" }));

    await waitFor(() =>
      expect(onContextChange).toHaveBeenLastCalledWith(
        expect.objectContaining({ vesselState: { vessel: VESSEL, lesions: [lesion], stents: [] } })
      )
    );
  });

  async function openVessel() {
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={null} disabled={false} />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Demo Patient A" })).toBeTruthy());
    fireEvent.change(screen.getByLabelText("Patient", { selector: "select" }), { target: { value: "p1" } });
    await waitFor(() => expect(screen.getByLabelText("Vessel name")).toBeTruthy());
    fireEvent.click(screen.getByRole("button", { name: "Create vessel" }));
    await waitFor(() =>
      expect(onContextChange).toHaveBeenLastCalledWith(expect.objectContaining({ vesselState: expect.anything() }))
    );
  }

  function stentBodies(): Record<string, unknown>[] {
    return fetchMock.mock.calls
      .filter(([url, init]) => String(url).endsWith("/vessels/v1/stents") && init?.method === "POST")
      .map(([, init]) => JSON.parse(String(init?.body)) as Record<string, unknown>);
  }

  function stubVesselFlow() {
    stubFetch({
      "GET /patients": () => jsonResponse({ patients: [PATIENT] }),
      "GET /patients/p1/procedures": () => jsonResponse({ procedures: [] }),
      "POST /vessels": () => jsonResponse(VESSEL),
      "POST /vessels/v1/stents": () => jsonResponse({ stent_id: "s1" }),
      "GET /vessels/v1/state": () => jsonResponse({ vessel: VESSEL, lesions: [], stents: [] }),
    });
  }

  it("offers an optional, collapsed 'Simulated progression' section in the stent form", async () => {
    stubVesselFlow();
    await openVessel();
    const section = screen.getByTestId("progression-section") as HTMLDetailsElement;
    expect(section.open).toBe(false);
    expect(section.querySelector("summary")?.textContent).toBe("Simulated progression (time-compressed, synthetic)");
  });

  it("adds a stent without progression fields when the final effectiveness is left empty", async () => {
    stubVesselFlow();
    await openVessel();
    fireEvent.click(screen.getByRole("button", { name: "Add stent" }));
    await waitFor(() => expect(stentBodies()).toHaveLength(1));
    expect(stentBodies()[0]).toEqual({ model_name: "Generic DES 3.0x18mm", effectiveness: 0.85 });
  });

  it("sends the progression fields when a final effectiveness is given", async () => {
    stubVesselFlow();
    await openVessel();
    fireEvent.change(screen.getByLabelText("Final effectiveness (0-1)"), { target: { value: "0.25" } });
    fireEvent.click(screen.getByRole("button", { name: "Add stent" }));
    await waitFor(() => expect(stentBodies()).toHaveLength(1));
    expect(stentBodies()[0]).toMatchObject({
      effectiveness: 0.85,
      progression_final_effectiveness: 0.25,
      progression_duration_s: 180,
      progression_shape: "sigmoid",
    });
  });

  it("rejects a final effectiveness that is not lower than the start, without calling the backend", async () => {
    stubVesselFlow();
    await openVessel();
    fireEvent.change(screen.getByLabelText("Final effectiveness (0-1)"), { target: { value: "0.9" } });
    fireEvent.click(screen.getByRole("button", { name: "Add stent" }));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toMatch(/lower than the starting/));
    expect(stentBodies()).toHaveLength(0);
  });

  it("disables every control while disabled=true", async () => {
    stubFetch({ "GET /patients": () => jsonResponse({ patients: [PATIENT] }) });
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={null} disabled={true} />);
    await waitFor(() => expect(screen.getByRole("option", { name: "Demo Patient A" })).toBeTruthy());

    expect((screen.getByLabelText("Patient", { selector: "select" }) as HTMLSelectElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Create patient" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("fetches and reports the given monitoring session's real event history", async () => {
    // MonitoringSessionSummary's own rendering of `session` is unit-tested
    // in core/MonitoringSessionSummary.test.tsx -- SimulationPanel now
    // owns `monitoringSession` directly and renders that component
    // itself (final demonstration polish); this component's only
    // remaining responsibility toward a given session is fetching and
    // reporting its real event history, which this test covers.
    const severeEvent = {
      event_id: "e1",
      session_id: "mon1",
      recorded_at: "t",
      event_type: "flow_state_severe",
      severity: "warning",
      message: "ML flow-state classification transitioned to 'severe'",
      resolved: false,
    };
    stubFetch({
      "GET /patients": () => jsonResponse({ patients: [] }),
      "GET /monitoring/sessions/mon1/events": () => jsonResponse({ events: [severeEvent] }),
    });
    const session = {
      session_id: "mon1",
      patient_id: "p1",
      procedure_id: null,
      vessel_id: null,
      simulation_session_id: "sim1",
      scenario_id: "severe",
      status: "running" as const,
      started_at: "t",
      ended_at: null,
      created_at: "t",
      updated_at: "t",
      ws_url: "/simulation/sim1/stream",
    };
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={session} disabled={true} />);

    await waitFor(() =>
      expect(onContextChange).toHaveBeenLastCalledWith(expect.objectContaining({ events: [severeEvent] }))
    );
  });

  it("never fabricates events -- shows the empty state until the real endpoint returns some", async () => {
    stubFetch({
      "GET /patients": () => jsonResponse({ patients: [] }),
      "GET /monitoring/sessions/mon1/events": () => jsonResponse({ events: [] }),
    });
    const session = {
      session_id: "mon1",
      patient_id: "p1",
      procedure_id: null,
      vessel_id: null,
      simulation_session_id: "sim1",
      scenario_id: "severe",
      status: "running" as const,
      started_at: "t",
      ended_at: null,
      created_at: "t",
      updated_at: "t",
      ws_url: "/simulation/sim1/stream",
    };
    render(<ClinicalContextPanel onContextChange={onContextChange} monitoringSession={session} disabled={true} />);

    await act(async () => {});
    expect(onContextChange).toHaveBeenLastCalledWith(expect.objectContaining({ events: [] }));
  });
});
