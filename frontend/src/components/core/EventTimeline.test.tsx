/** Tests for `EventTimeline` (Core Phase 1 frontend foundation). */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import type { MonitoringEvent } from "../../api/coreTypes";
import { EventTimeline } from "./EventTimeline";

const EVENT: MonitoringEvent = {
  event_id: "e1",
  session_id: "s1",
  recorded_at: "t",
  event_type: "threshold_crossed",
  severity: "warning",
  message: "Simulated pressure drop exceeded threshold.",
  resolved: false,
};

describe("EventTimeline", () => {
  afterEach(() => {
    cleanup();
  });

  it("shows the empty state when there are no events", () => {
    render(<EventTimeline events={[]} />);
    expect(screen.getByTestId("event-timeline-empty")).toBeTruthy();
  });

  it("renders one item per event", () => {
    render(<EventTimeline events={[EVENT, { ...EVENT, event_id: "e2" }]} />);
    expect(screen.getAllByTestId("event-timeline-item")).toHaveLength(2);
  });

  it("includes the event type, severity, and message", () => {
    render(<EventTimeline events={[EVENT]} />);
    const text = screen.getByTestId("event-timeline-item").textContent ?? "";
    expect(text).toContain("threshold_crossed");
    expect(text).toContain("warning");
    expect(text).toContain("Simulated pressure drop exceeded threshold.");
  });

  it("marks resolved events distinctly", () => {
    render(<EventTimeline events={[{ ...EVENT, resolved: true }]} />);
    expect(screen.getByTestId("event-timeline-item").textContent).toContain("[resolved]");
  });
});
