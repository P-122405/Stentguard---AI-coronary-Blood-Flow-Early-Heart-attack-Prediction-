/**
 * Tests for `useSimulation` (Phase 6 Step 4). Mocks the REST client
 * functions it calls (`startSimulation`/`stopSimulation`) directly --
 * matching `SimulationPanel`'s own established "mock at the module
 * boundary" convention -- and uses `MockWebSocket` as the global
 * `WebSocket` for the underlying Step 3 stream hook it composes.
 */
import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import * as apiClient from "../api/client";
import type { ApiResult, SimulationStartResponse, SimulationStopResponse, StreamFrame } from "../api/types";
import { MockWebSocket } from "../testUtils/mockWebSocket";
import { useSimulation } from "./useSimulation";

vi.mock("../api/client", async () => {
  const actual = await vi.importActual<typeof import("../api/client")>("../api/client");
  return {
    ...actual,
    startSimulation: vi.fn(),
    stopSimulation: vi.fn(),
  };
});

const startSimulationMock = vi.mocked(apiClient.startSimulation);
const stopSimulationMock = vi.mocked(apiClient.stopSimulation);

const VALID_FRAME: StreamFrame = {
  t: 1.0,
  pressure: { proximal: 118.2, distal: 96.4 },
  flow: { proximal: 4.1, distal: 4.1 },
  geometry: { baseline_radius_mm: 1.5, effective_radius_mm: 0.9, vessel_length_mm: 40, stenosis_length_mm: 8 },
  ml_prediction: null,
};

function startResponse(overrides: Partial<SimulationStartResponse> = {}): ApiResult<SimulationStartResponse> {
  return {
    ok: true,
    data: {
      session_id: "session-1",
      scenario_id: "severe",
      status: "running",
      ws_url: "/simulation/session-1/stream",
      ...overrides,
    },
  };
}

describe("useSimulation", () => {
  beforeEach(() => {
    MockWebSocket.reset();
    vi.stubGlobal("WebSocket", MockWebSocket);
    startSimulationMock.mockReset();
    stopSimulationMock.mockReset();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("starts idle with no session, frame, or error", () => {
    const { result } = renderHook(() => useSimulation());

    expect(result.current.status).toBe("idle");
    expect(result.current.sessionId).toBeNull();
    expect(result.current.scenarioId).toBeNull();
    expect(result.current.latestFrame).toBeNull();
    expect(result.current.error).toBeNull();
  });

  it("startExisting attaches directly by session id/ws_url, skipping POST /simulation/start", async () => {
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.startExisting("mon-linked-1", "severe", "/simulation/mon-linked-1/stream");
    });

    expect(result.current.status).toBe("connecting");
    expect(result.current.sessionId).toBe("mon-linked-1");
    expect(result.current.scenarioId).toBe("severe");
    expect(MockWebSocket.latest().url).toBe("ws://localhost:8000/simulation/mon-linked-1/stream");
    expect(startSimulationMock).not.toHaveBeenCalled();

    act(() => {
      MockWebSocket.latest().emitOpen();
    });
    expect(result.current.status).toBe("running");
  });

  it("startExisting is ignored while a session is already active", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));

    act(() => {
      result.current.startExisting("mon-linked-1", "healthy", "/simulation/mon-linked-1/stream");
    });

    // The original REST-started session is untouched.
    expect(result.current.sessionId).toBe("session-1");
    expect(result.current.scenarioId).toBe("severe");
  });

  it("moves idle -> starting -> connecting -> running, connecting the real WS stream", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    expect(result.current.status).toBe("starting");

    await waitFor(() => expect(result.current.status).toBe("connecting"));
    expect(result.current.sessionId).toBe("session-1");
    expect(result.current.scenarioId).toBe("severe");
    expect(MockWebSocket.latest().url).toBe("ws://localhost:8000/simulation/session-1/stream");

    act(() => {
      MockWebSocket.latest().emitOpen();
    });
    expect(result.current.status).toBe("running");
  });

  it("goes to error status with a safe message when the start REST call fails", async () => {
    startSimulationMock.mockResolvedValueOnce({
      ok: false,
      error: { kind: "http", message: "unknown scenario id: 'nope'", status: 404 },
    });
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("nope");
    });

    await waitFor(() => expect(result.current.status).toBe("error"));
    expect(result.current.error).toBe("unknown scenario id: 'nope'");
    expect(result.current.sessionId).toBeNull();
    expect(MockWebSocket.instances).toHaveLength(0);
  });

  it("ignores a second start() call while a session is already active", async () => {
    startSimulationMock.mockResolvedValue(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
      result.current.start("severe"); // synchronous duplicate, before the first REST call resolves
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));

    expect(startSimulationMock).toHaveBeenCalledTimes(1);
    expect(MockWebSocket.instances).toHaveLength(1);
  });

  it("exposes a received StreamFrame as latestFrame", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitMessage(VALID_FRAME);
    });

    expect(result.current.latestFrame).toEqual(VALID_FRAME);
  });

  it("pause() and resume() drive status between running and paused via the real WS control messages", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));
    act(() => {
      MockWebSocket.latest().emitOpen();
    });

    act(() => {
      result.current.pause();
    });
    expect(result.current.status).toBe("paused");
    expect(MockWebSocket.latest().sent).toEqual([JSON.stringify({ action: "pause" })]);

    act(() => {
      result.current.resume();
    });
    expect(result.current.status).toBe("running");
    expect(MockWebSocket.latest().sent).toEqual([
      JSON.stringify({ action: "pause" }),
      JSON.stringify({ action: "resume" }),
    ]);
  });

  it("pause() is a no-op before the stream is open", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));
    act(() => {
      result.current.pause();
    });

    expect(result.current.status).toBe("connecting");
    expect(MockWebSocket.latest().sent).toEqual([]);
  });

  it("stop() calls the REST endpoint, disconnects the socket, and reaches stopped", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    stopSimulationMock.mockResolvedValueOnce({ ok: true, data: { session_id: "session-1", status: "stopped" } });
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));
    act(() => {
      MockWebSocket.latest().emitOpen();
    });
    const socket = MockWebSocket.latest();

    act(() => {
      result.current.stop();
    });
    expect(result.current.status).toBe("stopping");

    await waitFor(() => expect(result.current.status).toBe("stopped"));
    expect(stopSimulationMock).toHaveBeenCalledWith("session-1");
    expect(result.current.sessionId).toBeNull();
    expect(socket.readyState).toBe(MockWebSocket.CLOSED);
  });

  it("ignores a second stop() call while one is already in flight", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    let resolveStop: (value: ApiResult<SimulationStopResponse>) => void = () => {};
    stopSimulationMock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveStop = resolve;
      })
    );
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));
    act(() => {
      MockWebSocket.latest().emitOpen();
    });

    act(() => {
      result.current.stop();
      result.current.stop();
    });
    expect(stopSimulationMock).toHaveBeenCalledTimes(1);

    act(() => {
      resolveStop({ ok: true, data: { session_id: "session-1", status: "stopped" } });
    });
    await waitFor(() => expect(result.current.status).toBe("stopped"));
  });

  it("stop() is a no-op when no session is active", () => {
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.stop();
    });

    expect(stopSimulationMock).not.toHaveBeenCalled();
    expect(result.current.status).toBe("idle");
  });

  it("handles natural completion (server-initiated normal close) by reaching stopped without a stop() call", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));
    act(() => {
      MockWebSocket.latest().emitOpen();
    });

    act(() => {
      MockWebSocket.latest().emitClose(1000, "", true);
    });

    expect(result.current.status).toBe("stopped");
    expect(result.current.sessionId).toBeNull();
    expect(stopSimulationMock).not.toHaveBeenCalled();
  });

  it("maps an unknown-session close (4404) to error, not a successful stop", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));

    act(() => {
      MockWebSocket.latest().emitClose(4404, "unknown session id: 'session-1'", false);
    });

    expect(result.current.status).toBe("error");
    expect(result.current.error).toBe("This simulation session no longer exists.");
    expect(result.current.error).not.toMatch(/session-1/);
  });

  it("maps an already-stopped close (4409) to stopped, not error", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));

    act(() => {
      MockWebSocket.latest().emitClose(4409, "session already stopped", false);
    });

    expect(result.current.status).toBe("stopped");
  });

  it("maps an abnormal close to error", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));
    act(() => {
      MockWebSocket.latest().emitOpen();
    });

    act(() => {
      MockWebSocket.latest().emitClose(1006, "", false);
    });

    expect(result.current.status).toBe("error");
  });

  it("allows starting a fresh session again after reaching stopped", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));
    act(() => {
      MockWebSocket.latest().emitOpen();
      MockWebSocket.latest().emitClose(1000, "", true);
    });
    expect(result.current.status).toBe("stopped");

    startSimulationMock.mockResolvedValueOnce(startResponse({ session_id: "session-2" }));
    act(() => {
      result.current.start("severe");
    });

    await waitFor(() => expect(result.current.status).toBe("connecting"));
    expect(result.current.sessionId).toBe("session-2");
    expect(MockWebSocket.instances).toHaveLength(2);
  });

  it("does not update state after unmount", async () => {
    startSimulationMock.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          setTimeout(() => resolve(startResponse()), 10);
        })
    );
    const { result, unmount } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    unmount();

    await new Promise((resolve) => setTimeout(resolve, 20));
    // No assertion beyond "did not throw" -- React would warn/throw on a
    // state update against an unmounted hook if mountedRef weren't honored.
  });

  it("never fabricates a StreamFrame -- latestFrame stays null until the real backend sends one", async () => {
    startSimulationMock.mockResolvedValueOnce(startResponse());
    const { result } = renderHook(() => useSimulation());

    act(() => {
      result.current.start("severe");
    });
    await waitFor(() => expect(result.current.status).toBe("connecting"));
    act(() => {
      MockWebSocket.latest().emitOpen();
    });

    expect(result.current.status).toBe("running");
    expect(result.current.latestFrame).toBeNull();
  });
});
