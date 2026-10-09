import { describe, expect, it } from "vitest";

import { parseProgression } from "./progression";

describe("parseProgression (mirrors the backend's StentCreateRequest rules)", () => {
  it("means no progression when the final effectiveness is blank", () => {
    expect(parseProgression("", "180", "sigmoid", 0.85)).toEqual({});
  });

  it("returns the request fields for a valid progression", () => {
    expect(parseProgression("0.25", "180", "sigmoid", 0.85)).toEqual({
      progression_final_effectiveness: 0.25,
      progression_duration_s: 180,
      progression_shape: "sigmoid",
    });
  });

  it.each([
    ["-0.1", "180", /between 0 and 1/],
    ["1.2", "180", /between 0 and 1/],
    ["0.85", "180", /lower than the starting/],
    ["0.9", "180", /lower than the starting/],
    ["0.25", "29", /between 30 and 3600/],
    ["0.25", "3601", /between 30 and 3600/],
    ["0.25", "", /between 30 and 3600/],
  ])("rejects final %s / duration %s", (final, duration, message) => {
    expect(parseProgression(final, duration, "linear", 0.85)).toMatch(message);
  });

  it("accepts the inclusive duration bounds", () => {
    expect(typeof parseProgression("0.25", "30", "linear", 0.85)).toBe("object");
    expect(typeof parseProgression("0.25", "3600", "linear", 0.85)).toBe("object");
  });
});
