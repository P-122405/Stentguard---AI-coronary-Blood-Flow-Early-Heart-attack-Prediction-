import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { PatientOverviewEntry } from "../api/coreTypes";
import { PatientList } from "./PatientList";

const ROW: PatientOverviewEntry = {
  patient_id: "p1",
  label: "Patient A - well-deployed stent",
  procedure_id: "proc-1",
  vessel_id: "v1",
  vessel_name: "LAD segment 1",
  baseline_radius_mm: 2,
  baseline_length_mm: 40,
  lesion_severity_pct: 80,
  stent_model: "DES 3.0x18mm (well deployed)",
  stent_effectiveness: 0.95,
  stent_deployment_state: "deployed",
  progression_final_effectiveness: null,
  progression_duration_s: null,
  progression_shape: null,
  residual_stenosis_pct: 4,
  comparison_status: "within healthy range",
  pressure_drop_ratio: 1.0266,
  monitorable: true,
  not_monitorable_reason: null,
};

const NO_VESSEL: PatientOverviewEntry = {
  ...ROW,
  patient_id: "p2",
  label: "No vessel yet",
  procedure_id: null,
  vessel_id: null,
  vessel_name: null,
  lesion_severity_pct: null,
  stent_model: null,
  stent_effectiveness: null,
  stent_deployment_state: null,
  progression_final_effectiveness: null,
  progression_duration_s: null,
  progression_shape: null,
  residual_stenosis_pct: null,
  comparison_status: null,
  pressure_drop_ratio: null,
  monitorable: false,
  not_monitorable_reason: "No vessel recorded for this patient.",
};

function renderList(props: Partial<React.ComponentProps<typeof PatientList>> = {}) {
  const onSelect = vi.fn();
  render(
    <PatientList
      patients={[ROW, NO_VESSEL]}
      loading={false}
      error={null}
      selectedPatientId={null}
      onSelect={onSelect}
      disabled={false}
      {...props}
    />
  );
  return onSelect;
}

describe("PatientList", () => {
  afterEach(cleanup);

  it("shows the name, vessel, stent summary and narrowing after stent per patient", () => {
    renderList();
    const row = screen.getByTestId("patient-row-p1");
    for (const text of ["Patient A - well-deployed stent", "LAD segment 1", "DES 3.0x18mm (well deployed)", "0.95", "Narrowing after stent4%"]) {
      expect(row.textContent).toContain(text);
    }
    expect(row.querySelector('[data-testid="patient-residual-stenosis"]')?.textContent).toBe("4%");
  });

  it("is a native button, so the whole card is clickable and keyboard-focusable", () => {
    const onSelect = renderList();
    const row = screen.getByTestId("patient-row-p1");
    expect(row.tagName).toBe("BUTTON");
    row.focus();
    expect(document.activeElement).toBe(row);
    row.click();
    expect(onSelect).toHaveBeenCalledTimes(1);
  });

  it("sorts most serious first, then by name, with patients that cannot be monitored last", () => {
    render(
      <PatientList
        patients={[NO_VESSEL, ROW, { ...ROW, patient_id: "pz", label: "Patient Z", comparison_status: "deviating" }, { ...ROW, patient_id: "pd", label: "Patient D", comparison_status: "significantly deviating" }, { ...ROW, patient_id: "pc", label: "Patient C", comparison_status: "deviating" }]}
        loading={false}
        error={null}
        selectedPatientId={null}
        onSelect={vi.fn()}
        disabled={false}
      />
    );
    const order = screen.getAllByRole("option").map((el) => el.getAttribute("data-testid"));
    expect(order).toEqual(["patient-row-pd", "patient-row-pc", "patient-row-pz", "patient-row-p1", "patient-row-p2"]);
  });

  it("shows a placeholder for the narrowing after stent when the patient cannot be monitored", () => {
    renderList();
    const row = screen.getByTestId("patient-row-p2");
    expect(row.querySelector('[data-testid="patient-residual-stenosis"]')?.textContent).toBe("--");
  });

  it("marks a patient that cannot be monitored, with the reason, and shows placeholders for missing facts", () => {
    renderList();
    const row = screen.getByTestId("patient-row-p2");
    expect(row.textContent).toContain("Cannot be monitored: No vessel recorded");
    expect(row.textContent).toContain("--");
  });

  it("reports the selected entry and marks it selected", () => {
    const onSelect = renderList({ selectedPatientId: "p1" });
    expect(screen.getByTestId("patient-row-p1").getAttribute("aria-selected")).toBe("true");
    expect(screen.getByTestId("patient-row-p2").getAttribute("aria-selected")).toBe("false");
    fireEvent.click(screen.getByTestId("patient-row-p2"));
    expect(onSelect).toHaveBeenCalledWith(NO_VESSEL);
  });

  it("locks every other row while disabled", () => {
    renderList({ selectedPatientId: "p1", disabled: true });
    expect((screen.getByTestId("patient-row-p1") as HTMLButtonElement).disabled).toBe(false);
    expect((screen.getByTestId("patient-row-p2") as HTMLButtonElement).disabled).toBe(true);
  });

  it("shows loading, error and empty states", () => {
    const { rerender } = render(
      <PatientList patients={[]} loading error={null} selectedPatientId={null} onSelect={vi.fn()} disabled={false} />
    );
    expect(screen.getByText("Loading patients...")).toBeTruthy();
    rerender(
      <PatientList patients={[]} loading={false} error="boom" selectedPatientId={null} onSelect={vi.fn()} disabled={false} />
    );
    expect(screen.getByRole("alert").textContent).toBe("Could not load patients: boom");
    rerender(
      <PatientList patients={[]} loading={false} error={null} selectedPatientId={null} onSelect={vi.fn()} disabled={false} />
    );
    expect(screen.getByTestId("patient-list-empty").textContent).toContain("seed_demo_patients.py");
  });
});

describe("PatientList: physics status badge", () => {
  afterEach(cleanup);

  it("shows each monitorable patient's backend status as a badge with symbol, text and ratio", () => {
    render(
      <PatientList
        patients={[
          ROW,
          { ...ROW, patient_id: "pb", label: "Patient B", comparison_status: "deviating", pressure_drop_ratio: 1.1001 },
          {
            ...ROW,
            patient_id: "pd",
            label: "Patient D",
            comparison_status: "significantly deviating",
            pressure_drop_ratio: 4.852,
          },
          NO_VESSEL,
        ]}
        loading={false}
        error={null}
        selectedPatientId={null}
        onSelect={vi.fn()}
        disabled={false}
      />
    );
    const badges = screen.getAllByTestId("patient-status");
    // Sorted most serious first: significantly deviating, deviating, then within healthy range.
    expect(badges.map((b) => b.textContent?.trim())).toEqual([
      "significantly deviating (pressure drop 4.85x)",
      "deviating (pressure drop 1.10x)",
      "within healthy range (pressure drop 1.03x)",
    ]);
    expect(badges.map((b) => b.getAttribute("data-tone"))).toEqual(["danger", "warn", "ok"]);
  });
});

describe("PatientList: progressive tag", () => {
  afterEach(cleanup);

  it("tags only the patient with a simulated progression, with the progression spelled out", () => {
    const patientE = {
      ...ROW,
      patient_id: "pe",
      label: "Patient E - progressive restenosis",
      stent_effectiveness: 0.85,
      progression_final_effectiveness: 0.25,
      progression_duration_s: 180,
      progression_shape: "sigmoid",
    };
    render(
      <PatientList
        patients={[ROW, patientE]}
        loading={false}
        error={null}
        selectedPatientId={null}
        onSelect={vi.fn()}
        disabled={false}
      />
    );
    const tags = screen.getAllByTestId("patient-progressive-tag");
    expect(tags).toHaveLength(1);
    expect(tags[0].textContent).toBe("progressive");
    expect(tags[0].closest("button")?.textContent).toContain("Patient E");
    expect(screen.getByTestId("patient-progression").textContent).toBe(
      "Simulated progression (time-compressed, synthetic): effectiveness 0.85 to 0.25 over 180 s (sigmoid). The status shown is the starting one."
    );
  });
});
