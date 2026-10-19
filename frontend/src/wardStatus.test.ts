import { describe, expect, it } from "vitest";

import { badgeFor, deviationPct, formatDeviation, sparklineGeometry } from "./wardStatus";

describe("badgeFor", () => {
  it("maps each backend status to its badge", () => {
    expect(badgeFor("within healthy range")).toBe("normal");
    expect(badgeFor("deviating")).toBe("warning");
    expect(badgeFor("significantly deviating")).toBe("critical");
  });

  it("shows no reading until the backend has a status", () => {
    expect(badgeFor(null)).toBe("no-reading");
    expect(badgeFor("something new")).toBe("no-reading");
  });
});

describe("deviationPct and formatDeviation", () => {
  it("expresses the ratio as a percentage above the healthy reference", () => {
    expect(formatDeviation(deviationPct(1.25))).toBe("+25%");
    expect(formatDeviation(deviationPct(3.25))).toBe("+225%");
  });

  it("shows a signed value, zero without a sign, and -- without a reading", () => {
    expect(formatDeviation(deviationPct(0.98))).toBe("-2%");
    expect(formatDeviation(deviationPct(1))).toBe("0%");
    expect(formatDeviation(deviationPct(null))).toBe("--");
  });
});

describe("sparklineGeometry", () => {
  it("needs at least two points", () => {
    expect(sparklineGeometry([])).toBeNull();
    expect(sparklineGeometry([5])).toBeNull();
  });

  it("always places the 0% baseline on screen, even when every value is above it", () => {
    const geometry = sparklineGeometry([10, 20]);
    expect(geometry?.baselineY).toBe(22);
    expect(geometry?.line).toBe("0.00,12.00 100.00,2.00");
  });

  it("uses the baseline as the bottom of the scale when every value is below it", () => {
    const geometry = sparklineGeometry([-10, -20]);
    expect(geometry?.baselineY).toBe(2);
  });
});
