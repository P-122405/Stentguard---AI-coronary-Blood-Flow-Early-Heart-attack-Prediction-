import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { comparisonFor } from "../testUtils/comparisonFixtures";
import { ComparisonPanel, formatElapsed, LIMITATION_ANCHOR_ID } from "./ComparisonPanel";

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
    const { rerender } = render(<ComparisonPanel comparison={null} active={false} />);
    expect(screen.getByTestId("comparison-empty").textContent).toMatch(/Select a patient/);
    expect(screen.queryByTestId("elapsed-clock")).toBeNull(); // the patient header owns the only clock
    rerender(<ComparisonPanel comparison={null} active />);
    expect(screen.getByTestId("comparison-empty").textContent).toMatch(/Waiting for the first frame/);
  });

  it.each(["A", "B", "D"] as const)(
    "Patient %s: shows no status badge, icon or sentence (the header badge owns the overall status)",
    (patient) => {
      const { container } = render(<ComparisonPanel comparison={comparisonFor(patient)} active />);
      expect(screen.queryByTestId("comparison-status")).toBeNull();
      expect(screen.queryByTestId("comparison-sentence")).toBeNull();
      expect(container.querySelector("svg.status-icon")).toBeNull();
      expect(container.querySelector("[data-tone]")).toBeNull();
    }
  );

  it("shows each difference and ratio once, with the table ahead of the disagreement and limitation notes (Patient D)", () => {
    render(<ComparisonPanel comparison={comparisonFor("D")} active />);
    const cells = (key: string) =>
      Array.from(screen.getByTestId(`comparison-row-${key}`).querySelectorAll("td")).map((td) => td.textContent);
    expect(cells("narrowing")).toEqual(["+56.0 percentage points", "--"]);
    expect(cells("lumen-area")).toEqual(["-10.13 mm²", "19.4% of healthy"]);
    expect(cells("pressure-drop")).toEqual(["+1.803 mmHg", "4.85x"]);
    expect(cells("velocity")).toEqual(["+0.928 m/s", "5.17x"]);
    expect(cells("resistance")).toEqual(["--", "4.85x"]);
  });

  it("gives the lumen area its own mm² values, since no chart reads them out", () => {
    render(<ComparisonPanel comparison={comparisonFor("D")} active />);
    const label = screen.getByTestId("comparison-row-lumen-area").querySelector("th")?.textContent ?? "";
    expect(label).toContain("patient 2.43 mm², healthy reference 12.57 mm²");
  });

  it("does not repeat raw values that the pressure-drop, velocity and narrowing charts already read out", () => {
    render(<ComparisonPanel comparison={comparisonFor("D")} active />);
    const rowText = (key: string) => screen.getByTestId(`comparison-row-${key}`).textContent ?? "";
    expect(rowText("pressure-drop")).not.toMatch(/2\.271|0\.468/);
    expect(rowText("velocity")).not.toMatch(/1\.151|0\.223/);
    expect(rowText("narrowing")).not.toMatch(/56\.0 %|0\.0 %/);
    expect(screen.queryByTestId("comparison-pressure-drops")).toBeNull();
    expect(screen.queryByTestId("comparison-velocity")).toBeNull();
  });

  it("no longer repeats the physics status or the ML class in a result block; the ML card owns the ML reading", () => {
    render(<ComparisonPanel comparison={comparisonFor("D")} active />);
    expect(screen.queryByTestId("physics-result")).toBeNull();
    expect(screen.queryByTestId("ml-result")).toBeNull();
    expect(screen.queryByTestId("comparison-ml")).toBeNull();
    expect(screen.queryByTestId("comparison-ratio")).toBeNull();
  });

  it("states the physics thresholds once, in the footer note", () => {
    render(<ComparisonPanel comparison={comparisonFor("D")} active />);
    expect(screen.getByTestId("comparison-panel").querySelector(".card-note")?.textContent).toMatch(
      /within healthy range up to 1\.08x, deviating up to 3\.25x/
    );
  });

  it("shows a neutral disagreement note for a Patient B frame, naming both results", () => {
    render(<ComparisonPanel comparison={comparisonFor("B")} active />);
    const note = screen.getByTestId("method-disagreement");
    expect(note.textContent).toContain("The two methods disagree");
    expect(note.textContent).toContain("near the healthy/mild boundary");
    expect(note.textContent).toContain("deviating");
    expect(note.textContent).toContain("healthy");
    expect(note.getAttribute("role")).toBe("note");
    expect(note.querySelector("a")?.getAttribute("href")).toBe(`#${LIMITATION_ANCHOR_ID}`);
    expect(document.getElementById(LIMITATION_ANCHOR_ID)).not.toBeNull();
  });

  it("shows no disagreement note for a Patient D frame", () => {
    render(<ComparisonPanel comparison={comparisonFor("D")} active />);
    expect(screen.queryByTestId("method-disagreement")).toBeNull();
  });

  it("shows no disagreement note before the first ML prediction", () => {
    render(
      <ComparisonPanel
        comparison={comparisonFor("B", { ml_flow_state: null, ml_confidence: null, ml_agrees_with_status: null })}
        active
      />
    );
    expect(screen.queryByTestId("method-disagreement")).toBeNull();
  });

  it("still shows the live absolute pressure and flow differences with signs", () => {
    render(
      <ComparisonPanel
        comparison={comparisonFor("C", { pressure_difference_mmhg: 0.18, pressure_difference_pct: 0.3 })}
        active
      />
    );
    expect(screen.getByTestId("comparison-pressure-diff").textContent).toBe("+0.18 mmHg (+0.30%)");
    expect(screen.getByTestId("comparison-flow-diff").textContent).toBe("0.00 mL/s (0.00%)");
  });

  it("keeps the velocity difference and ratio in the table, with its sign", () => {
    render(<ComparisonPanel comparison={comparisonFor("C")} active />);
    const cells = Array.from(screen.getByTestId("comparison-row-velocity").querySelectorAll("td")).map((td) => td.textContent ?? "");
    expect(cells[0]).toMatch(/^\+\d\.\d{3} m\/s$/);
    expect(cells[1]).toMatch(/^\d\.\d{2}x$/);
  });

  it("states that the thresholds are synthetic and non-clinical", () => {
    render(<ComparisonPanel comparison={comparisonFor("C")} active />);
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
        active
      />
    );
    expect(screen.getByTestId("comparison-progression").textContent).toContain("final value reached, holding");
  });
});
