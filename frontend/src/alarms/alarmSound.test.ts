import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AlarmSound, URGENT_REPEAT_MS } from "./alarmSound";

class FakeNode {
  connect = vi.fn();
}

class FakeOscillator extends FakeNode {
  type = "sine";
  frequency = { value: 0 };
  start = vi.fn();
  stop = vi.fn();
}

class FakeGain extends FakeNode {
  gain = {
    setValueAtTime: vi.fn(),
    exponentialRampToValueAtTime: vi.fn(),
  };
}

function fakeContext(state: "running" | "suspended" = "running") {
  const oscillators: FakeOscillator[] = [];
  const ctx = {
    state,
    currentTime: 10,
    destination: {},
    resume: vi.fn(() => Promise.resolve()),
    close: vi.fn(() => Promise.resolve()),
    createOscillator: () => {
      const osc = new FakeOscillator();
      oscillators.push(osc);
      return osc;
    },
    createGain: () => new FakeGain(),
  };
  return { ctx, oscillators };
}

describe("AlarmSound", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("does nothing and reports unavailable when the browser has no audio context", () => {
    const sound = new AlarmSound(() => null);
    expect(sound.enable()).toBe(false);
    expect(() => sound.playChime("warning")).not.toThrow();
    expect(() => sound.setUrgentRepeating(true)).not.toThrow();
  });

  it("reports unavailable when creating the audio context throws", () => {
    const sound = new AlarmSound(() => {
      throw new Error("blocked");
    });
    expect(sound.enable()).toBe(false);
  });

  it("plays the warning chime as two beeps and the critical tone as three", () => {
    const { ctx, oscillators } = fakeContext();
    const sound = new AlarmSound(() => ctx as unknown as AudioContext);
    expect(sound.enable()).toBe(true);

    sound.playChime("warning");
    expect(oscillators).toHaveLength(2);
    expect(oscillators.map((o) => o.start.mock.calls[0][0])).toEqual([10, 10.35]);

    oscillators.length = 0;
    sound.playChime("critical");
    expect(oscillators).toHaveLength(3);
  });

  it("resumes a suspended context on enable", () => {
    const { ctx } = fakeContext("suspended");
    new AlarmSound(() => ctx as unknown as AudioContext).enable();
    expect(ctx.resume).toHaveBeenCalledOnce();
  });

  it("repeats the urgent tone until stopped and never starts a second timer", () => {
    const { ctx, oscillators } = fakeContext();
    const sound = new AlarmSound(() => ctx as unknown as AudioContext);
    sound.enable();

    sound.setUrgentRepeating(true);
    sound.setUrgentRepeating(true);
    expect(oscillators).toHaveLength(3); // one immediate tone, not two

    oscillators.length = 0;
    vi.advanceTimersByTime(URGENT_REPEAT_MS);
    expect(oscillators).toHaveLength(3);

    sound.setUrgentRepeating(false);
    oscillators.length = 0;
    vi.advanceTimersByTime(URGENT_REPEAT_MS * 3);
    expect(oscillators).toHaveLength(0);
  });

  it("stops the repeat and closes the context on dispose", () => {
    const { ctx } = fakeContext();
    const sound = new AlarmSound(() => ctx as unknown as AudioContext);
    sound.enable();
    sound.setUrgentRepeating(true);
    sound.dispose();
    expect(ctx.close).toHaveBeenCalledOnce();
  });
});
