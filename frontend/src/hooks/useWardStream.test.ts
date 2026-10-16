import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { MockWebSocket } from "../testUtils/mockWebSocket";
import { WARD_RECONNECT_MS, parseWardSnapshot, useWardStream } from "./useWardStream";

const SNAPSHOT = {
  running: true,
  disclaimer: "Simulated ward: synthetic patients, simulated alarms, not a clinical alarm system.",
  generated_at: "2026-10-16T10:00:00+00:00",
  patients: [],
  alarms: [],
};

describe("parseWardSnapshot", () => {
  it("accepts a snapshot with the expected shape", () => {
    expect(parseWardSnapshot(JSON.stringify(SNAPSHOT))).toEqual(SNAPSHOT);
  });

  it("rejects non-JSON, non-strings and objects without the summary fields", () => {
    expect(parseWardSnapshot("not json")).toBeNull();
    expect(parseWardSnapshot(42)).toBeNull();
    expect(parseWardSnapshot(JSON.stringify({ running: true }))).toBeNull();
    expect(parseWardSnapshot(JSON.stringify({ running: "yes", patients: [], alarms: [] }))).toBeNull();
    expect(parseWardSnapshot("null")).toBeNull();
  });
});

describe("useWardStream", () => {
  beforeEach(() => {
    MockWebSocket.reset();
    vi.stubGlobal("WebSocket", MockWebSocket);
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("connects to the ward stream, shows the open state, and keeps the latest snapshot", () => {
    const { result } = renderHook(() => useWardStream());
    expect(result.current.connection).toBe("connecting");
    expect(MockWebSocket.latest().url).toContain("/ward/stream");

    act(() => MockWebSocket.latest().emitOpen());
    expect(result.current.connection).toBe("open");

    act(() => MockWebSocket.latest().emitMessage(SNAPSHOT));
    expect(result.current.snapshot).toEqual(SNAPSHOT);
  });

  it("drops a malformed frame and keeps the previous snapshot", () => {
    const { result } = renderHook(() => useWardStream());
    act(() => MockWebSocket.latest().emitOpen());
    act(() => MockWebSocket.latest().emitMessage(SNAPSHOT));
    act(() => MockWebSocket.latest().emitMessage("{broken"));
    expect(result.current.snapshot).toEqual(SNAPSHOT);
  });

  it("reconnects after the socket closes, and not after unmount", () => {
    const { result, unmount } = renderHook(() => useWardStream());
    act(() => MockWebSocket.latest().emitOpen());
    act(() => MockWebSocket.latest().emitClose(1006, "gone"));
    expect(result.current.connection).toBe("closed");

    const before = MockWebSocket.instances.length;
    act(() => vi.advanceTimersByTime(WARD_RECONNECT_MS));
    expect(MockWebSocket.instances.length).toBe(before + 1);

    unmount();
    const after = MockWebSocket.instances.length;
    act(() => vi.advanceTimersByTime(WARD_RECONNECT_MS * 5));
    expect(MockWebSocket.instances.length).toBe(after);
  });
});
