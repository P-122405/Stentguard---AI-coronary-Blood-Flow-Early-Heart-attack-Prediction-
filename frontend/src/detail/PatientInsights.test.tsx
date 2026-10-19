import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { SeriesPoint } from "../api/historyTypes";
import { PatientInsights } from "./PatientInsights";

function point(t: number, status: SeriesPoint["status"]): SeriesPoint {
  return {
    t,
    at: new Date(Date.parse("2026-10-16T10:00:00Z") + t * 1000).toISOString(),
    patient_pressure_drop_mmhg: 24,
    reference_pressure_drop_mmhg: 12,
    pressure_drop_ratio: 2,
    status,
    ml_flow_state: "mild",
    ml_agrees_with_status: true,
    patient_flow_ml_s: 2,
    reference_flow_ml_s: 2,
    patient_velocity_m_s: 0.4,
    reference_velocity_m_s: 0.2,
  };
}

describe("PatientInsights", () => {
  afterEach(cleanup);

  it("draws the time in each status as a bar with durations", () => {
    const points = [
      ...Array.from({ length: 60 }, (_, t) => point(t, "within healthy range")),
      ...Array.from({ length: 60 }, (_, t) => point(60 + t, "significantly deviating")),
    ];
    render(<PatientInsights points={points} alarms={[]} nowMs={Date.parse("2026-10-16T10:02:00Z")} warningDeviationPct={8} />);
    expect(screen.getByTestId("insight-bar-normal")).toBeTruthy();
    expect(screen.getByTestId("insight-bar-critical")).toBeTruthy();
    expect(screen.queryByTestId("insight-bar-warning")).toBeNull();
    const legend = within(screen.getByTestId("insight-status")).getByRole("list");
    expect(legend.textContent).toContain("Normal: 1 min 0 s");
  });

  it("shows the agreement percentage and the peak", () => {
    const points = [point(0, "within healthy range"), point(1, "within healthy range")];
    render(<PatientInsights points={points} alarms={[]} nowMs={0} warningDeviationPct={8} />);
    expect(screen.getByTestId("insight-agreement").textContent).toContain("Agreed for 100% of 2 comparable readings");
    expect(screen.getByTestId("insight-peak").textContent).toContain("+100%");
  });

  it("says so when there is nothing to read yet", () => {
    render(<PatientInsights points={[]} alarms={[]} nowMs={0} warningDeviationPct={8} />);
    expect(screen.getByText("Waiting for readings")).toBeTruthy();
    expect(screen.getByTestId("insight-lines").textContent).toContain("No notable pattern so far.");
  });
});
