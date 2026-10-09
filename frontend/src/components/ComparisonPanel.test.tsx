import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { comparisonFor } from "../testUtils/comparisonFixtures";
import { ComparisonPanel, formatElapsed, LIMITATION_ANCHOR_ID, statusSentence } from "./ComparisonPanel";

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

describe("statusSentence", () => {
  it("states the backend ratio in plain language", () => {
    expect(statusSentence(4.852)).toBe("Pressure drop is 4.85 times the healthy reference.");
    expect(statusSentence(1.0266)).toBe("Pressure drop is 1.03 times the healthy reference.");
    expect(statusSentence(1.0)).toBe("Pressure drop is the same as the healthy reference.");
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

  it("leads with a large status badge and a plain-language sentence", () => {
    render(<ComparisonPanel comparison={comparisonFor("D")} elapsedSeconds={125} active />);
    const badge = screen.getByTestId("comparison-status");
    expect(badge.textContent).toContain("significantly deviating");
    expect(badge.textContent).toContain("!!");
    expect(screen.getByTestId("comparison-sentence").textContent).toBe(
      "Pressure drop is 4.85 times the healthy reference."
    );
    expect(screen.getByTestId("elapsed-clock").textContent).toBe("02:05");
    // The badge comes before the table of differences.
    const table = screen.getByTestId("comparison-table");
    expect(badge.compareDocumentPosition(table) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it.each([
    ["A", "within healthy range", "ok", "✓"],
    ["B", "deviating", "warn", "!"],
    ["D", "significantly deviating", "danger", "!!"],
  ] as const)("Patient %s: conveys '%s' by text and symbol, not colour alone", (patient, status, tone, symbol) => {
    render(<ComparisonPanel comparison={comparisonFor(patient)} elapsedSeconds={1} active />);
    const badge = screen.getByTestId("comparison-status");
    expect(badge.getAttribute("data-tone")).toBe(tone);
    expect(badge.textContent).toContain(status);
    expect(badge.textContent).toContain(symbol);
  });

  it("shows each differing quantity as patient, reference and difference (Patient D)", () => {
    render(<ComparisonPanel comparison={comparisonFor("D")} elapsedSeconds={1} active />);
    const cells = (key: string) =>
      Array.from(screen.getByTestId(`comparison-row-${key}`).querySelectorAll("td")).map((td) => td.textContent);
    expect(cells("narrowing")).toEqual(["56.0 %", "0.0 %", "+56.0 percentage points"]);
    expect(cells("lumen-area")).toEqual(["2.43 mm²", "12.57 mm²", "-10.13 mm² (19.4% of healthy)"]);
    expect(cells("pressure-drop")).toEqual(["2.271 mmHg", "0.468 mmHg", "+1.803 mmHg (4.85x)"]);
    expect(cells("velocity")).toEqual(["1.151 m/s", "0.223 m/s", "+0.928 m/s (5.17x)"]);
    expect(cells("resistance")).toEqual(["1.081e+8 Pa·s/m³", "2.228e+7 Pa·s/m³", "4.85x"]);
  });

  it("shows the physics comparison and the ML classifier as two separately labelled results", () => {
    render(<ComparisonPanel comparison={comparisonFor("D")} elapsedSeconds={1} active />);
    const physics = screen.getByTestId("physics-result");
    const ml = screen.getByTestId("ml-result");
    expect(physics.textContent).toContain("Physics comparison");
    expect(physics.textContent).toContain("significantly deviating");
    expect(screen.getByTestId("comparison-ratio").textContent).toBe("4.85x");
    expect(physics.textContent).toContain("thresholds 1.08 and 3.25");
    expect(ml.textContent).toContain("ML classifier");
    expect(screen.getByTestId("comparison-ml").textContent).toBe("moderate (confidence 1.00)");
  });

  it("shows a neutral disagreement note for a Patient B frame, keeping both results visible", () => {
    render(<ComparisonPanel comparison={comparisonFor("B")} elapsedSeconds={1} active />);
    const note = screen.getByTestId("method-disagreement");
    expect(note.textContent).toContain("The two methods disagree");
    expect(note.textContent).toContain("near the healthy/mild boundary");
    expect(note.getAttribute("role")).toBe("note");
    expect(note.querySelector("a")?.getAttribute("href")).toBe(`#${LIMITATION_ANCHOR_ID}`);
    expect(document.getElementById(LIMITATION_ANCHOR_ID)).not.toBeNull();
    // Neither result is hidden.
    expect(screen.getByTestId("physics-result").textContent).toContain("deviating");
    expect(screen.getByTestId("comparison-ml").textContent).toBe("healthy (confidence 0.68)");
  });

  it("shows no disagreement note for a Patient D frame", () => {
    render(<ComparisonPanel comparison={comparisonFor("D")} elapsedSeconds={1} active />);
    expect(screen.queryByTestId("method-disagreement")).toBeNull();
  });

  it("shows no disagreement note before the first ML prediction", () => {
    render(
      <ComparisonPanel
        comparison={comparisonFor("B", { ml_flow_state: null, ml_confidence: null, ml_agrees_with_status: null })}
        elapsedSeconds={1}
        active
      />
    );
    expect(screen.queryByTestId("method-disagreement")).toBeNull();
    expect(screen.getByTestId("comparison-ml").textContent).toBe("warming up");
  });

  it("still shows the live per-frame values with signs", () => {
    render(
      <ComparisonPanel
        comparison={comparisonFor("C", { pressure_difference_mmhg: 0.18, pressure_difference_pct: 0.3 })}
        elapsedSeconds={1}
        active
      />
    );
    expect(screen.getByTestId("comparison-pressure-diff").textContent).toBe("+0.18 mmHg (+0.30%)");
    expect(screen.getByTestId("comparison-flow-diff").textContent).toBe("0.00 mL/s (0.00%)");
    expect(screen.getByTestId("comparison-pressure-drops").textContent).toBe("0.726 / 0.468 mmHg");
    expect(screen.getByTestId("comparison-velocity").textContent).toBe("+0.259 m/s (2.16x)");
  });

  it("states that the thresholds are synthetic and non-clinical", () => {
    render(<ComparisonPanel comparison={comparisonFor("C")} elapsedSeconds={1} active />);
    expect(screen.getByTestId("comparison-panel").textContent).toMatch(/synthetic, non-clinical thresholds/);
  });
});

describe("ComparisonPanel: trend and simulated progression", () => {
  afterEach(cleanup);

  const PROGRESSION = {
    label: "Simulated progression (time-compressed, synthetic)",
    effectiveness: 0.55,
    residual_stenosis_pct: 36,
    fraction_complete: 0.5,
    active: true,
    start_effectiveness: 0.85,
    final_effectiveness: 0.25,
    duration_s: 180,
    shape: "sigmoid" as const,
  };

  it("shows a rising trend with its rate and the labelled linear estimate to the next threshold", () => {
    render(
      <ComparisonPanel
        comparison={comparisonFor("C", {
          trend: { direction: "rising", rate_per_s: 0.0412, window_s: 10, next_threshold: 3.25, seconds_to_next_threshold: 41.7 },
          progression: PROGRESSION,
        })}
        elapsedSeconds={90}
        active
      />
    );
    const trend = screen.getByTestId("comparison-trend");
    expect(trend.textContent).toContain("Trend");
    expect(trend.textContent).toContain("rising, +0.0412 per s over the last 10 s");
    expect(screen.getByTestId("comparison-trend-estimate").textContent).toBe(
      "; next threshold 3.25 in about 42 s (linear estimate)"
    );
    const progression = screen.getByTestId("comparison-progression");
    expect(progression.textContent).toContain("Simulated progression (time-compressed, synthetic)");
    expect(progression.textContent).toContain("narrowing 36.0%");
    expect(progression.textContent).toContain("50% of the way to 0.25");
  });

  it.each([
    ["stable", 0, "stable (0.0000 per s over the last 10 s)"],
    ["falling", -0.02, "falling, -0.0200 per s over the last 10 s"],
  ] as const)("shows a %s trend without an estimate", (direction, rate, text) => {
    render(
      <ComparisonPanel
        comparison={comparisonFor("D", {
          trend: { direction, rate_per_s: rate, window_s: 10, next_threshold: null, seconds_to_next_threshold: null },
        })}
        elapsedSeconds={1}
        active
      />
    );
    expect(screen.getByTestId("comparison-trend").textContent).toContain(text);
    expect(screen.queryByTestId("comparison-trend-estimate")).toBeNull();
    expect(screen.queryByTestId("comparison-progression")).toBeNull();
  });

  it("says when the progression has reached its final value", () => {
    render(
      <ComparisonPanel
        comparison={comparisonFor("D", { progression: { ...PROGRESSION, active: false, fraction_complete: 1 } })}
        elapsedSeconds={1}
        active
      />
    );
    expect(screen.getByTestId("comparison-progression").textContent).toContain("final value reached, holding");
  });
});
