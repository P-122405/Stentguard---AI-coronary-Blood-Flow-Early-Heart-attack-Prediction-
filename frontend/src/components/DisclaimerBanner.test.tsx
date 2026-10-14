/**
 * Tests for `DisclaimerBanner` (Phase 6 Step 7).
 */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { DisclaimerBanner } from "./DisclaimerBanner";

describe("DisclaimerBanner", () => {
  afterEach(() => {
    cleanup();
  });

  it("renders", () => {
    render(<DisclaimerBanner />);
    expect(screen.getByTestId("disclaimer-banner")).toBeTruthy();
  });

  it("contains non-clinical/research framing", () => {
    render(<DisclaimerBanner />);
    const text = screen.getByTestId("disclaimer-banner").textContent ?? "";
    expect(text).toMatch(/educational and research simulation/i);
  });

  it("explicitly states it is not a medical/diagnostic tool", () => {
    render(<DisclaimerBanner />);
    const text = screen.getByTestId("disclaimer-banner").textContent ?? "";
    expect(text).toMatch(/not a medical device/i);
    expect(text).toMatch(/not intended to diagnose, treat, cure, or prevent/i);
    expect(text).toMatch(/substitute for a qualified clinician/i);
  });

  it("shows a one-line summary, with the full notice in a disclosure", () => {
    render(<DisclaimerBanner />);
    const banner = screen.getByTestId("disclaimer-banner");
    const details = banner.querySelector("details");
    expect(details).toBeTruthy();
    expect(details?.querySelector("summary")?.textContent).toBe("Full notice");
    expect(details?.open).toBe(false);
    expect(banner.querySelector(".disclaimer-summary")?.textContent).toMatch(/Not a medical device/);
  });

  it("renders identically regardless of any prediction state (it takes no props)", () => {
    const { unmount } = render(<DisclaimerBanner />);
    const first = screen.getByTestId("disclaimer-banner").textContent;
    unmount();
    render(<DisclaimerBanner />);
    const second = screen.getByTestId("disclaimer-banner").textContent;
    expect(first).toBe(second);
  });
});
