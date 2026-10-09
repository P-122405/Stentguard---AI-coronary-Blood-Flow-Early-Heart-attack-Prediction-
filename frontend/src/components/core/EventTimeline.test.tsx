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

describe("EventTimeline: newest first, with timestamps", () => {
  afterEach(cleanup);

  it("lists status changes and trend warnings newest first, each with its time", () => {
    const base = { session_id: "s", resolved: false };
    render(
      <EventTimeline
        events={[
          { ...base, event_id: "1", recorded_at: "2026-10-10T09:00:01+00:00", event_type: "comparison_status_changed", severity: "warning", message: "to deviating" },
          { ...base, event_id: "2", recorded_at: "2026-10-10T09:01:20+00:00", event_type: "trend_warning", severity: "warning", message: "linear estimate 29 s" },
          { ...base, event_id: "3", recorded_at: "2026-10-10T09:01:42+00:00", event_type: "comparison_status_changed", severity: "critical", message: "to significantly deviating" },
        ]}
      />
    );
    const items = screen.getAllByTestId("event-timeline-item");
    expect(items.map((i) => i.getAttribute("data-event-type"))).toEqual([
      "comparison_status_changed",
      "trend_warning",
      "comparison_status_changed",
    ]);
    expect(items[0].textContent).toContain("09:01:42 UTC");
    expect(items[0].textContent).toContain("to significantly deviating");
    expect(items[1].textContent).toContain("09:01:20 UTC");
    expect(items[2].textContent).toContain("09:00:01 UTC");
  });
});
