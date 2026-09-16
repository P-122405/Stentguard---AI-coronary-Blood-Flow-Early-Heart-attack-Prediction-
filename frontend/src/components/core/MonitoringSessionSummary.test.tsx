/** Tests for `MonitoringSessionSummary` (Core Phase 1 frontend foundation). */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { MonitoringSession } from "../../api/coreTypes";
import { MonitoringSessionSummary } from "./MonitoringSessionSummary";

const SESSION: MonitoringSession = {
  session_id: "s1",
  patient_id: "p1",
  procedure_id: null,
  vessel_id: null,
  simulation_session_id: null,
  scenario_id: "severe",
  status: "running",
  started_at: "2026-09-01T10:00:00Z",
  ended_at: null,
  created_at: "t",
  updated_at: "t",
  ws_url: null,
};

describe("MonitoringSessionSummary", () => {
  afterEach(() => {
    cleanup();
  });

  it("shows the empty state when no session is given", () => {
    render(<MonitoringSessionSummary session={null} />);
    expect(screen.getByTestId("monitoring-session-summary-empty")).toBeTruthy();
  });

  it("renders the session id and scenario", () => {
    render(<MonitoringSessionSummary session={SESSION} />);
    expect(screen.getByTestId("monitoring-session-id").textContent).toBe("s1");
    const text = screen.getByTestId("monitoring-session-summary").textContent ?? "";
    expect(text).toContain("severe");
  });

  it("renders the MonitoringStatus badge reflecting the session's status", () => {
    render(<MonitoringSessionSummary session={SESSION} />);
    expect(screen.getByTestId("monitoring-status").textContent).toBe("Status: running");
  });

  it("does not render a status badge when there is no session", () => {
    render(<MonitoringSessionSummary session={null} />);
    expect(screen.queryByTestId("monitoring-status")).toBeNull();
  });
});
