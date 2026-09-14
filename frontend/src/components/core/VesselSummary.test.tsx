/** Tests for `VesselSummary` (Core Phase 1 frontend foundation). */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { VesselState } from "../../api/coreTypes";
import { VesselSummary } from "./VesselSummary";

const VESSEL_STATE: VesselState = {
  vessel: {
    vessel_id: "v1",
    patient_id: "p1",
    procedure_id: null,
    name: "LAD segment 1",
    vessel_type: "coronary",
    baseline_radius_mm: 2.0,
    baseline_length_mm: 40.0,
    created_at: "t",
    updated_at: "t",
  },
  lesions: [
    {
      lesion_id: "l1",
      vessel_id: "v1",
      location_frac: 0.5,
      severity_pct: 80,
      length_mm: 6,
      created_at: "t",
      updated_at: "t",
    },
  ],
  stents: [],
};

const STENTED_VESSEL_STATE: VesselState = {
  ...VESSEL_STATE,
  stents: [
    {
      stent_id: "s1",
      vessel_id: "v1",
      model_name: "Generic DES 3.0x18mm",
      location_frac: 0.5,
      deployment_state: "deployed",
      effectiveness: 0.85,
      created_at: "t",
      updated_at: "t",
    },
  ],
};

describe("VesselSummary", () => {
  afterEach(() => {
    cleanup();
  });

  it("shows the empty state when no vessel state is given", () => {
    render(<VesselSummary vesselState={null} />);
    expect(screen.getByTestId("vessel-summary-core-empty")).toBeTruthy();
  });

  it("renders the vessel's name and geometry", () => {
    render(<VesselSummary vesselState={VESSEL_STATE} />);
    expect(screen.getByTestId("vessel-name").textContent).toBe("LAD segment 1");
    const text = screen.getByTestId("vessel-summary-core").textContent ?? "";
    expect(text).toContain("2");
    expect(text).toContain("40");
  });

  it("reports lesion/stent counts", () => {
    render(<VesselSummary vesselState={VESSEL_STATE} />);
    expect(screen.getByTestId("vessel-lesion-stent-count").textContent).toBe("1 / 0");
  });

  it("summarizes the first lesion's severity as a simulated/research estimate", () => {
    render(<VesselSummary vesselState={VESSEL_STATE} />);
    const text = screen.getByTestId("vessel-lesion-summary").textContent ?? "";
    expect(text).toContain("80");
    expect(text).toMatch(/simulated\/research estimate/i);
  });

  it("omits the lesion-summary line when there are no lesions", () => {
    render(<VesselSummary vesselState={{ ...VESSEL_STATE, lesions: [] }} />);
    expect(screen.queryByTestId("vessel-lesion-summary")).toBeNull();
  });

  it("includes the lesion location when recorded", () => {
    render(<VesselSummary vesselState={VESSEL_STATE} />);
    expect(screen.getByTestId("vessel-lesion-summary").textContent).toContain("50% along the vessel");
  });

  it("omits lesion location when not recorded", () => {
    const state = { ...VESSEL_STATE, lesions: [{ ...VESSEL_STATE.lesions[0], location_frac: null }] };
    render(<VesselSummary vesselState={state} />);
    expect(screen.getByTestId("vessel-lesion-summary").textContent).not.toContain("along the vessel");
  });

  it("shows deployment state, effectiveness, and location for a real recorded stent", () => {
    render(<VesselSummary vesselState={STENTED_VESSEL_STATE} />);
    const text = screen.getByTestId("vessel-stent-summary").textContent ?? "";
    expect(text).toContain("Generic DES 3.0x18mm");
    expect(text).toContain("deployed");
    expect(text).toContain("85% effectiveness");
    expect(text).toContain("50% along the vessel");
    expect(text).toMatch(/not a device specification/i);
  });

  it("omits effectiveness/location from the stent summary when not recorded, never fabricating them", () => {
    const state = {
      ...STENTED_VESSEL_STATE,
      stents: [{ ...STENTED_VESSEL_STATE.stents[0], effectiveness: null, location_frac: null, model_name: null }],
    };
    render(<VesselSummary vesselState={state} />);
    const text = screen.getByTestId("vessel-stent-summary").textContent ?? "";
    expect(text).toContain("Stent"); // falls back to a generic label, never a fabricated model name
    expect(text).toContain("deployed");
    expect(text).not.toContain("effectiveness");
    expect(text).not.toContain("along the vessel");
  });

  it("omits the stent-summary line when there are no stents", () => {
    render(<VesselSummary vesselState={VESSEL_STATE} />);
    expect(screen.queryByTestId("vessel-stent-summary")).toBeNull();
  });
});
