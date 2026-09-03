/** Tests for `ProcedureSummary` (Core Phase 1 frontend foundation). */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { Procedure } from "../../api/coreTypes";
import { ProcedureSummary } from "./ProcedureSummary";

const PROCEDURE: Procedure = {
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

describe("ProcedureSummary", () => {
  afterEach(() => {
    cleanup();
  });

  it("shows the empty state when no procedure is given", () => {
    render(<ProcedureSummary procedure={null} />);
    expect(screen.getByTestId("procedure-summary-empty")).toBeTruthy();
  });

  it("renders the procedure type and target vessel", () => {
    render(<ProcedureSummary procedure={PROCEDURE} />);
    expect(screen.getByTestId("procedure-type").textContent).toBe("diagnostic_angiography");
    const text = screen.getByTestId("procedure-summary").textContent ?? "";
    expect(text).toContain("LAD");
    expect(text).toContain("planned");
  });
});
