/**
 * Tests for `useSimulationStream` (Phase 6 Step 3). Uses
 * `MockWebSocket` (see `../testUtils/mockWebSocket`) as the global
 * `WebSocket` so every test is deterministic and has no real network
 * dependency -- matching this repo's existing "mock at the platform
 * boundary" convention (see `api/client.test.ts`'s mocked `fetch`).
 */
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { StreamFrame } from "../api/types";
import { MockWebSocket } from "../testUtils/mockWebSocket";
import { useSimulationStream } from "./useSimulationStream";

// Phase 10 Step 2: mirrors the real backend's
// `backend.app.schemas.inference.NON_CLINICAL_DISCLAIMER`.
const TEST_DISCLAIMER =
  "Not a medical device. This is a synthetic, physics-simulator-trained " +
  "classification signal, never a diagnosis. Confidence is a model " +
  "confidence signal, never a diagnostic probability or a claim of " +
  "medical certainty.";

const VALID_FRAME: StreamFrame = {
  t: 3.482,
  pressure: { proximal: 118.2, distal: 96.4 },
  flow: { proximal: 4.1, distal: 4.1 },
  geometry: {
    baseline_radius_mm: 1.5,
    effective_radius_mm: 0.9,
    vessel_length_mm: 40,
    stenosis_length_mm: 8,
  },
  ml_prediction: { flow_state: "moderate", confidence: 0.82, disclaimer: TEST_DISCLAIMER },
};

describe("useSimulationStream", () => {
  beforeEach(() => {
    MockWebSocket.reset();
    vi.stubGlobal("WebSocket", MockWebSocket);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("starts idle with no frame, error, or close info", () => {
    const { result } = renderHook(() => useSimulationStream());

    expect(result.current.connectionState).toBe("idle");
    expect(result.current.latestFrame).toBeNull();
    expect(result.current.isStreaming).toBe(false);
    expect(result.current.isPaused).toBe(false);
    expect(result.current.error).toBeNull();
    expect(result.current.closeInfo).toBeNull();
  });

  it("moves to connecting then open, and constructs the socket against the resolved ws URL", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
    });
    expect(result.current.connectionState).toBe("connecting");
    expect(MockWebSocket.latest().url).toBe("ws://localhost:8000/simulation/abc-123/stream");

    act(() => {
      MockWebSocket.latest().emitOpen();
    });
    expect(result.current.connectionState).toBe("open");
    expect(result.current.isStreaming).toBe(true);
  });

  it("exposes a valid received StreamFrame as latestFrame", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
    });

    act(() => {
      MockWebSocket.latest().emitMessage(VALID_FRAME);
    });

    expect(result.current.latestFrame).toEqual(VALID_FRAME);
  });

  it("accepts a StreamFrame whose ml_prediction is null", () => {
    const { result } = renderHook(() => useSimulationStream());
    const frame = { ...VALID_FRAME, ml_prediction: null };

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
    });
    act(() => {
      MockWebSocket.latest().emitMessage(frame);
    });

    expect(result.current.latestFrame).toEqual(frame);
  });

  it("ignores a malformed (non-JSON) message without crashing or updating latestFrame", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
    });
    act(() => {
      MockWebSocket.latest().emitMessage("not json{{{");
    });

    expect(result.current.latestFrame).toBeNull();
    expect(result.current.error).toBeNull();
  });

  it("ignores a structurally invalid JSON message (missing required fields) without updating latestFrame", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
    });
    act(() => {
      MockWebSocket.latest().emitMessage({ hello: "world" });
    });

    expect(result.current.latestFrame).toBeNull();
  });

  it("does not update latestFrame with an already-received frame after a malformed one arrives, and keeps accepting later valid frames", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage(VALID_FRAME);
    });
    act(() => {
      MockWebSocket.latest().emitMessage({ garbage: true });
    });
    expect(result.current.latestFrame).toEqual(VALID_FRAME);

    const nextFrame = { ...VALID_FRAME, t: 4.0 };
    act(() => {
      MockWebSocket.latest().emitMessage(nextFrame);
    });
    expect(result.current.latestFrame).toEqual(nextFrame);
  });

  it("exposes a user-safe error on a socket error event", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitError();
    });

    expect(result.current.error).toBeTruthy();
    expect(result.current.error).not.toMatch(/\/home\//);
    expect(result.current.error).not.toMatch(/Traceback/);
  });

  it("handles a normal close cleanly", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitClose(1000, "", true);
    });

    expect(result.current.connectionState).toBe("closed");
    expect(result.current.isStreaming).toBe(false);
    expect(result.current.closeInfo).toEqual({
      code: 1000,
      reason: "normal",
      message: "The simulation stream ended.",
    });
  });

  it("handles an abnormal close cleanly, distinct from a normal close", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitClose(1006, "", false);
    });

    expect(result.current.connectionState).toBe("closed");
    expect(result.current.closeInfo?.reason).toBe("abnormal");
  });

  it("maps close code 4404 to a session-not-found status, not a success", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitClose(4404, "unknown session id", false);
    });

    expect(result.current.closeInfo?.reason).toBe("session_not_found");
    expect(result.current.closeInfo?.code).toBe(4404);
    expect(result.current.closeInfo?.message).not.toMatch(/unknown session id/);
  });

  it("maps close code 4409 to an already-stopped status, not a success", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitClose(4409, "session already stopped", false);
    });

    expect(result.current.closeInfo?.reason).toBe("session_already_stopped");
    expect(result.current.closeInfo?.code).toBe(4409);
  });

  it("sends the exact pause control payload while open", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
    });
    act(() => {
      result.current.pause();
    });

    expect(MockWebSocket.latest().sent).toEqual([JSON.stringify({ action: "pause" })]);
    expect(result.current.isPaused).toBe(true);
  });

  it("sends the exact resume control payload while open", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
      result.current.pause();
    });
    act(() => {
      result.current.resume();
    });

    expect(MockWebSocket.latest().sent).toEqual([
      JSON.stringify({ action: "pause" }),
      JSON.stringify({ action: "resume" }),
    ]);
    expect(result.current.isPaused).toBe(false);
  });

  it("sends the exact stop control payload while open", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
    });
    act(() => {
      result.current.stop();
    });

    expect(MockWebSocket.latest().sent).toEqual([JSON.stringify({ action: "stop" })]);
  });

  it("does not send a control message through a socket that is not open", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      // still "connecting" -- never emitted open
      result.current.pause();
    });

    expect(MockWebSocket.latest().sent).toEqual([]);
  });

  it("does not send a control message after the socket has closed", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitClose(1000);
    });
    act(() => {
      result.current.stop();
    });

    expect(MockWebSocket.latest().sent).toEqual([]);
  });

  it("closes the previous socket and starts fresh when connect() is called again for a new session", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/session-1/stream");
      MockWebSocket.latest().emitOpen();
    });
    const firstSocket = MockWebSocket.latest();

    act(() => {
      result.current.connect("/simulation/session-2/stream");
    });

    expect(firstSocket.readyState).toBe(MockWebSocket.CLOSED);
    expect(MockWebSocket.latest().url).toBe("ws://localhost:8000/simulation/session-2/stream");
    expect(result.current.connectionState).toBe("connecting");
  });

  it("does not let a stale event from a superseded socket overwrite the newer session's state", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/session-1/stream");
      MockWebSocket.latest().emitOpen();
    });
    const staleSocket = MockWebSocket.latest();

    act(() => {
      result.current.connect("/simulation/session-2/stream");
      MockWebSocket.latest().emitOpen();
    });

    // A late message/close arriving on the superseded socket must be ignored.
    act(() => {
      staleSocket.emitMessage({ ...VALID_FRAME, t: 999 });
      staleSocket.emitClose(1000);
    });

    expect(result.current.connectionState).toBe("open");
    expect(result.current.latestFrame).toBeNull();
  });

  it("disconnect() closes the socket and clears streaming state", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage(VALID_FRAME);
    });
    act(() => {
      result.current.disconnect();
    });

    expect(result.current.connectionState).toBe("closed");
    expect(result.current.isStreaming).toBe(false);
    expect(MockWebSocket.latest().readyState).toBe(MockWebSocket.CLOSED);
  });

  it("closes the socket and stops updating state on unmount", () => {
    const { result, unmount } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
    });
    const socket = MockWebSocket.latest();

    unmount();

    expect(socket.readyState).toBe(MockWebSocket.CLOSED);
    // A late event after unmount must not throw (no React state update on an unmounted hook).
    expect(() => socket.emitMessage(VALID_FRAME)).not.toThrow();
  });

  it("treats a server internal-error close (1011) as an unexpected drop even when the close was clean", () => {
    const { result } = renderHook(() => useSimulationStream());

    act(() => {
      result.current.connect("/simulation/abc-123/stream");
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitClose(1011, "", true);
    });

    expect(result.current.connectionState).toBe("closed");
    expect(result.current.closeInfo?.reason).toBe("abnormal");
  });
});
