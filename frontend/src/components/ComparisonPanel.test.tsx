import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { ComparisonFrame } from "../api/types";
import { ComparisonPanel, formatElapsed } from "./ComparisonPanel";

function comparison(overrides: Partial<ComparisonFrame> = {}): ComparisonFrame {
  return {
    pressure_difference_mmhg: 1.8,
    pressure_difference_pct: 2.98,
    flow_difference_ml_s: 0,
    flow_difference_pct: 0,
    patient_pressure_drop_mmhg: 1.638,
    reference_pressure_drop_mmhg: 0.338,
    pressure_drop_ratio: 4.85,
    ml_flow_state: "moderate",
    ml_confidence: 0.97,
    status: "significantly deviating",
    ...overrides,
  };
}

describe("formatElapsed", () => {
  it.each([
    [0, "00:00"],
    [5.9, "00:05"],
    [65.4, "01:05"],
    [600, "10:00"],
    [3725, "1:02:05"],
  ])("%s s -> %s", (t, expected) => {
    expect(formatElapsed(t)).toBe(expected);
  });
});

describe("ComparisonPanel", () => {
  afterEach(cleanup);

  it("prompts to select a patient when idle, and waits for a frame when active", () => {
    const { rerender } = render(<ComparisonPanel comparison={null} elapsedSeconds={null} active={false} />);
    expect(screen.getByTestId("comparison-empty").textContent).toMatch(/Select a patient/);
    expect(screen.getByTestId("elapsed-clock").textContent).toBe("--:--");
    rerender(<ComparisonPanel comparison={null} elapsedSeconds={null} active />);
    expect(screen.getByTestId("comparison-empty").textContent).toMatch(/Waiting for the first frame/);
  });

  it("renders the backend comparison numbers as given, with signs", () => {
    render(<ComparisonPanel comparison={comparison()} elapsedSeconds={125} active />);
    expect(screen.getByTestId("comparison-pressure-diff").textContent).toBe("+1.80 mmHg (+2.98%)");
    expect(screen.getByTestId("comparison-flow-diff").textContent).toBe("0.00 mL/s (0.00%)");
    expect(screen.getByTestId("comparison-pressure-drops").textContent).toBe("1.638 / 0.338 mmHg");
    expect(screen.getByTestId("comparison-ratio").textContent).toBe("4.85x");
    expect(screen.getByTestId("comparison-ml").textContent).toBe("moderate (confidence 0.97)");
    expect(screen.getByTestId("elapsed-clock").textContent).toBe("02:05");
  });

  it.each([
    ["within healthy range", "ok", "✓"],
    ["deviating", "warn", "!"],
    ["significantly deviating", "danger", "!!"],
  ] as const)("conveys '%s' by text and symbol, not colour alone", (status, tone, symbol) => {
    render(<ComparisonPanel comparison={comparison({ status })} elapsedSeconds={1} active />);
    const badge = screen.getByTestId("comparison-status");
    expect(badge.getAttribute("data-tone")).toBe(tone);
    expect(badge.textContent).toContain(status);
    expect(badge.textContent).toContain(symbol);
  });

  it("shows 'warming up' before the patient has an ML class", () => {
    render(
      <ComparisonPanel comparison={comparison({ ml_flow_state: null, ml_confidence: null })} elapsedSeconds={1} active />
    );
    expect(screen.getByTestId("comparison-ml").textContent).toBe("warming up");
  });

  it("states that the thresholds are synthetic and non-clinical", () => {
    render(<ComparisonPanel comparison={comparison()} elapsedSeconds={1} active />);
    expect(screen.getByTestId("comparison-panel").textContent).toMatch(/synthetic, non-clinical thresholds/);
  });
});
