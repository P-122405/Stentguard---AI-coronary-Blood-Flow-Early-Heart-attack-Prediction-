/** Tests for `MonitoringStatus` (Core Phase 1 frontend foundation). */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { MonitoringStatus } from "./MonitoringStatus";

describe("MonitoringStatus", () => {
  afterEach(() => {
    cleanup();
  });

  it.each(["created", "running", "stopped"] as const)("renders 'Status: %s'", (status) => {
    render(<MonitoringStatus status={status} />);
    expect(screen.getByTestId("monitoring-status").textContent).toBe(`${status.charAt(0).toUpperCase()}${status.slice(1)}`);
  });

  it("exposes the status via data-status for CSS/test hooks", () => {
    render(<MonitoringStatus status="running" />);
    expect(screen.getByTestId("monitoring-status").getAttribute("data-status")).toBe("running");
  });
});
