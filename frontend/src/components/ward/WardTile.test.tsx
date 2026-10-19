import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { WardPatient } from "../../api/wardTypes";
import { WardTile } from "./WardTile";

function patient(overrides: Partial<WardPatient> = {}): WardPatient {
  return {
    patient_id: "p-a",
    name: "Patient A",
    monitoring_session_id: "m",
    simulation_session_id: "s",
    stent_model: "Stent X",
    elapsed_s: 42,
    status: "deviating",
    pressure_drop_ratio: 1.42,
    narrowing_pct: 12,
    ml: null,
    trend: { direction: "rising", seconds_to_next_threshold: null },
    alarm: null,
    ratio_history: [
      { t: 1, ratio: 1.1 },
      { t: 2, ratio: 1.42 },
    ],
    ...overrides,
  };
}

describe("WardTile", () => {
  afterEach(cleanup);

  it("shows who the patient is, the stent, the badge and the deviation", () => {
    render(<WardTile patient={patient()} onOpen={() => {}} />);
    expect(screen.getByText("Patient A")).toBeTruthy();
    expect(screen.getByText("ID p-a")).toBeTruthy();
    expect(screen.getByText("Stent X")).toBeTruthy();
    expect(screen.getByTestId("ward-tile-badge-p-a").textContent).toBe("Warning");
    expect(screen.getByTestId("ward-tile-deviation-p-a").textContent).toBe("+42%");
  });

  it("maps a significant deviation to a critical badge", () => {
    render(<WardTile patient={patient({ status: "significantly deviating", pressure_drop_ratio: 3.4 })} onOpen={() => {}} />);
    expect(screen.getByTestId("ward-tile-badge-p-a").textContent).toBe("Critical");
    expect(screen.getByTestId("ward-tile-badge-p-a").getAttribute("data-badge")).toBe("critical");
  });

  it("says there is no reading and no stent when the backend has neither", () => {
    render(
      <WardTile
        patient={patient({ status: null, pressure_drop_ratio: null, stent_model: null, elapsed_s: null, ratio_history: [] })}
        onOpen={() => {}}
      />
    );
    expect(screen.getByTestId("ward-tile-badge-p-a").textContent).toBe("No reading");
    expect(screen.getByTestId("ward-tile-deviation-p-a").textContent).toBe("--");
    expect(screen.getByText("No stent recorded")).toBeTruthy();
    expect(screen.getByText("Waiting for the first reading")).toBeTruthy();
  });

  it("notes an acknowledged alarm on the card", () => {
    render(
      <WardTile
        patient={patient({
          alarm: {
            id: "a1",
            patient_id: "p-a",
            patient_name: "Patient A",
            level: "warning",
            raised_at: "2026-10-16T10:00:00+00:00",
            cause: "deviating",
            metric: "Pressure drop vs healthy reference",
            value_pct: 12,
            acknowledged: true,
            acknowledged_at: "2026-10-16T10:00:05+00:00",
            doctor_notified_at: null,
            cleared_at: null,
            clear_reason: null,
          },
        })}
        onOpen={() => {}}
      />
    );
    expect(screen.getByText("Alarm acknowledged")).toBeTruthy();
  });

  it("opens the patient when the card is clicked", () => {
    const onOpen = vi.fn();
    render(<WardTile patient={patient()} onOpen={onOpen} />);
    fireEvent.click(screen.getByTestId("ward-tile-p-a"));
    expect(onOpen).toHaveBeenCalledTimes(1);
  });
});
