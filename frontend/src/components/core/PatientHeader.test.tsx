/** Tests for `PatientHeader` (Core Phase 1 frontend foundation). */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { Patient } from "../../api/coreTypes";
import { PatientHeader } from "./PatientHeader";

const PATIENT: Patient = {
  patient_id: "p1",
  label: "Demo Patient A",
  age_years: 58,
  sex: "female",
  notes: null,
  created_at: "t",
  updated_at: "t",
};

describe("PatientHeader", () => {
  afterEach(() => {
    cleanup();
  });

  it("shows the empty state when no patient is given", () => {
    render(<PatientHeader patient={null} />);
    expect(screen.getByTestId("patient-header-empty")).toBeTruthy();
  });

  it("renders the patient's label", () => {
    render(<PatientHeader patient={PATIENT} />);
    expect(screen.getByTestId("patient-label").textContent).toBe("Demo Patient A");
  });

  it("renders age/sex when present", () => {
    render(<PatientHeader patient={PATIENT} />);
    const text = screen.getByTestId("patient-header").textContent ?? "";
    expect(text).toContain("58");
    expect(text).toContain("female");
  });

  it("falls back to placeholders when age/sex are null", () => {
    render(<PatientHeader patient={{ ...PATIENT, age_years: null, sex: null }} />);
    const text = screen.getByTestId("patient-header").textContent ?? "";
    expect(text).toContain("--");
  });
});
