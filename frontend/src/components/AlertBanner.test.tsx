import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";

import type { StatusChange } from "../hooks/useSessionTrace";
import { AlertBanner, alertKey } from "./AlertBanner";

const TO_DEVIATING: StatusChange = { t: 20.4, from: "within healthy range", to: "deviating", at: "2026-10-10T09:00:20Z" };
const TO_SIGNIFICANT: StatusChange = {
  t: 101.6,
  from: "deviating",
  to: "significantly deviating",
  at: "2026-10-10T09:01:41Z",
};

function Harness({ changes }: { changes: StatusChange[] }) {
  const [dismissed, setDismissed] = useState<ReadonlySet<string>>(new Set());
  return (
    <AlertBanner changes={changes} dismissed={dismissed} onDismiss={(key) => setDismissed(new Set([...dismissed, key]))} />
  );
}

describe("AlertBanner", () => {
  afterEach(cleanup);

  it("renders nothing until the status has changed", () => {
    render(<Harness changes={[]} />);
    expect(screen.queryByTestId("alert-banner")).toBeNull();
  });

  it("shows the old and new status and when it happened, announced to screen readers", () => {
    render(<Harness changes={[TO_SIGNIFICANT]} />);
    const banner = screen.getByTestId("alert-banner");
    expect(banner.getAttribute("role")).toBe("alert");
    expect(banner.textContent).toContain("Status changed from deviating to significantly deviating");
    expect(banner.textContent).toContain("01:41 (101.60 s)");
    expect(banner.textContent).toContain("not a clinical alarm");
  });

  it("shows the recorded event times to two decimals, as in the report", () => {
    const first: StatusChange = { t: 24.65, from: "within healthy range", to: "deviating", at: "2026-10-14T00:24:00Z" };
    const second: StatusChange = { t: 77.4, from: "deviating", to: "significantly deviating", at: "2026-10-14T00:25:00Z" };
    render(<Harness changes={[first, second]} />);
    const [newest, older] = screen.getAllByTestId("alert-banner");
    expect(newest.textContent).toContain("(77.40 s)");
    expect(older.textContent).toContain("(24.65 s)");
  });

  it("styles deviating and significantly deviating distinctly, by icon and level, not colour alone", () => {
    render(<Harness changes={[TO_DEVIATING, TO_SIGNIFICANT]} />);
    const [newest, older] = screen.getAllByTestId("alert-banner");
    expect(newest.getAttribute("data-level")).toBe("significant");
    expect(newest.querySelector(".alert-banner-icon svg.status-icon")?.getAttribute("data-shape")).toBe("octagon");
    expect(newest.textContent).toContain("Now significantly deviating");
    expect(older.getAttribute("data-level")).toBe("deviating");
    expect(older.querySelector(".alert-banner-icon svg.status-icon")?.getAttribute("data-shape")).toBe("triangle");
    expect(older.textContent).toContain("Now deviating");
  });

  it("stays until dismissed, and dismissing one leaves the others", () => {
    render(<Harness changes={[TO_DEVIATING, TO_SIGNIFICANT]} />);
    expect(screen.getAllByTestId("alert-banner")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "Dismiss alert: status changed to significantly deviating" }));
    const remaining = screen.getAllByTestId("alert-banner");
    expect(remaining).toHaveLength(1);
    expect(remaining[0].getAttribute("data-level")).toBe("deviating");
    fireEvent.click(screen.getByRole("button", { name: "Dismiss alert: status changed to deviating" }));
    expect(screen.queryByTestId("alert-banner")).toBeNull();
  });

  it("keys alerts by time and transition", () => {
    expect(alertKey(TO_SIGNIFICANT)).toBe("101.6-deviating-significantly deviating");
  });
});
