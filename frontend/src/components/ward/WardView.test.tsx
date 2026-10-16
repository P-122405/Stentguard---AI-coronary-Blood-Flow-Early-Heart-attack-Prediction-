/**
 * The ward view: tile order, the alarm bar, acknowledging, starting and stopping, tile
 * attach, and the sound rules. The ward REST calls and the audio layer are mocked at
 * their module boundaries; the stream is a MockWebSocket driven by the tests.
 */
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApiResult } from "../../api/types";
import type { WardAcknowledgeResponse, WardAlarmView, WardPatient, WardSnapshot } from "../../api/wardTypes";
import { WARD_DISCLAIMER } from "../../api/wardTypes";
import { MockWebSocket } from "../../testUtils/mockWebSocket";

const sound = vi.hoisted(() => ({
  enable: vi.fn(() => true),
  playChime: vi.fn(),
  setUrgentRepeating: vi.fn(),
  dispose: vi.fn(),
}));

vi.mock("../../alarms/alarmSound", () => ({
  AlarmSound: class {
    enable = sound.enable;
    playChime = sound.playChime;
    setUrgentRepeating = sound.setUrgentRepeating;
    dispose = sound.dispose;
  },
}));

const api = vi.hoisted(() => ({
  startWard: vi.fn(),
  stopWard: vi.fn(),
  acknowledgeWardAlarm: vi.fn(),
}));

vi.mock("../../api/wardClient", async () => {
  const actual = await vi.importActual<typeof import("../../api/wardClient")>("../../api/wardClient");
  return { ...actual, ...api };
});

import { WardView, type WardAttachRequest } from "./WardView";

/** The project has no jest-dom matchers, so disabled state is read from the element directly. */
function disabledOf(element: HTMLElement): boolean {
  return (element as HTMLButtonElement).disabled;
}

function alarm(overrides: Partial<WardAlarmView> = {}): WardAlarmView {
  return {
    id: "alarm-1",
    patient_id: "p-d",
    patient_name: "Patient D",
    level: "critical",
    raised_at: "2026-10-16T10:00:00+00:00",
    cause: "already significantly deviating when the ward started",
    acknowledged: false,
    acknowledged_at: null,
    cleared_at: null,
    clear_reason: null,
    ...overrides,
  };
}

function patient(name: string, overrides: Partial<WardPatient> = {}): WardPatient {
  return {
    patient_id: `p-${name.slice(-1).toLowerCase()}`,
    name,
    monitoring_session_id: `m-${name}`,
    simulation_session_id: `s-${name}`,
    elapsed_s: 12,
    status: "within healthy range",
    pressure_drop_ratio: 0.1,
    narrowing_pct: 40,
    ml: { flow_state: "healthy", confidence: 0.9 },
    trend: null,
    alarm: null,
    ratio_history: [
      { t: 1, ratio: 0.1 },
      { t: 2, ratio: 0.2 },
    ],
    ...overrides,
  };
}

function snapshot(overrides: Partial<WardSnapshot> = {}): WardSnapshot {
  return {
    running: true,
    disclaimer: WARD_DISCLAIMER,
    generated_at: "2026-10-16T10:00:00+00:00",
    patients: [patient("Patient A"), patient("Patient D", { status: "significantly deviating", alarm: alarm() })],
    alarms: [],
    ...overrides,
  };
}

function push(data: WardSnapshot) {
  act(() => MockWebSocket.latest().emitMessage(data));
}

function renderWard(onOpenPatient = vi.fn(), onUnacknowledgedChange?: (count: number) => void) {
  return render(
    <WardView onOpenPatient={onOpenPatient} onUnacknowledgedChange={onUnacknowledgedChange} />
  );
}

describe("WardView", () => {
  beforeEach(() => {
    MockWebSocket.reset();
    vi.stubGlobal("WebSocket", MockWebSocket);
    sound.enable.mockReset().mockReturnValue(true);
    sound.playChime.mockReset();
    sound.setUrgentRepeating.mockReset();
    api.startWard.mockReset();
    api.stopWard.mockReset();
    api.acknowledgeWardAlarm.mockReset();
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("shows the simulated-ward disclaimer and a stopped ward with Start enabled", () => {
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    push(snapshot({ running: false, patients: [], alarms: [] }));
    expect(screen.getByTestId("ward-disclaimer").textContent).toContain("not a clinical alarm system");
    expect(disabledOf(screen.getByTestId("ward-start"))).toBe(false);
    expect(disabledOf(screen.getByTestId("ward-stop"))).toBe(true);
    expect(screen.getByTestId("ward-empty").textContent).toContain("not running");
  });

  it("orders tiles by alarm severity and shows the critical alarm", () => {
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    push(snapshot({ alarms: [alarm()] }));
    const grid = screen.getByTestId("ward-grid");
    const names = within(grid)
      .getAllByRole("button")
      .map((button) => button.querySelector(".ward-tile-name")?.textContent);
    expect(names).toEqual(["Patient D", "Patient A"]);
    expect(disabledOf(screen.getByTestId("ward-start"))).toBe(true);
    expect(disabledOf(screen.getByTestId("ward-stop"))).toBe(false);
  });

  it("lists active alarms in the alarm bar and acknowledges one through the API", async () => {
    const acknowledged = alarm({ acknowledged: true, acknowledged_at: "2026-10-16T10:00:05+00:00" });
    api.acknowledgeWardAlarm.mockResolvedValue({ ok: true, data: { alarm: acknowledged } } satisfies ApiResult<WardAcknowledgeResponse>);
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    push(snapshot({ alarms: [alarm()] }));

    const bar = screen.getByTestId("ward-alarm-bar");
    expect(within(bar).getByText("Critical")).toBeTruthy();
    fireEvent.click(within(bar).getByRole("button", { name: "Acknowledge critical alarm for Patient D" }));
    expect(api.acknowledgeWardAlarm).toHaveBeenCalledWith("alarm-1");
  });

  it("shows no alarms when the bar is empty", () => {
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    push(snapshot({ patients: [patient("Patient A")], alarms: [] }));
    expect(screen.getByTestId("ward-no-alarms").textContent).toBe("No active alarms.");
  });

  it("opens a patient's analysis with the ids of the ward's running session when its tile is clicked", () => {
    const onOpenPatient = vi.fn<(request: WardAttachRequest) => void>();
    renderWard(onOpenPatient);
    act(() => MockWebSocket.latest().emitOpen());
    push(snapshot());
    fireEvent.click(screen.getByTestId("ward-tile-p-a"));
    expect(onOpenPatient).toHaveBeenCalledWith({
      patientId: "p-a",
      monitoringSessionId: "m-Patient A",
      simulationSessionId: "s-Patient A",
      label: "Patient A",
    });
  });

  it("starts the ward and shows the error when it cannot start", async () => {
    api.startWard.mockResolvedValue({ ok: false, error: { kind: "http", status: 409, message: "already running" } });
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    push(snapshot({ running: false, patients: [], alarms: [] }));
    fireEvent.click(screen.getByTestId("ward-start"));
    expect(api.startWard).toHaveBeenCalledOnce();
    expect((await screen.findByRole("alert")).textContent).toContain("already running");
  });

  it("reports the unacknowledged alarm count to the parent", () => {
    const onCount = vi.fn();
    renderWard(vi.fn(), onCount);
    act(() => MockWebSocket.latest().emitOpen());
    push(snapshot({ alarms: [alarm(), alarm({ id: "alarm-2", level: "warning", acknowledged: true })] }));
    expect(onCount).toHaveBeenLastCalledWith(1);
  });

  it("does not play sound until the user enables it", () => {
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    push(snapshot({ alarms: [alarm({ id: "w", level: "warning" })] }));
    expect(sound.playChime).not.toHaveBeenCalled();
    expect(sound.setUrgentRepeating).not.toHaveBeenCalledWith(true);
  });

  it("plays one warning chime for a new warning once sound is on", () => {
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    fireEvent.click(screen.getByTestId("ward-enable-sound"));
    expect(sound.enable).toHaveBeenCalledOnce();

    const warning = alarm({ id: "w", level: "warning", patient_name: "Patient A", cause: "deviating" });
    push(snapshot({ alarms: [warning] }));
    push(snapshot({ alarms: [warning] }));
    expect(sound.playChime).toHaveBeenCalledTimes(1);
    expect(sound.playChime).toHaveBeenCalledWith("warning");
  });

  it("repeats the urgent tone while a critical is unacknowledged", () => {
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    fireEvent.click(screen.getByTestId("ward-enable-sound"));
    push(snapshot({ alarms: [alarm()] }));
    expect(sound.setUrgentRepeating).toHaveBeenLastCalledWith(true);

    push(snapshot({ alarms: [alarm({ acknowledged: true })] }));
    expect(sound.setUrgentRepeating).toHaveBeenLastCalledWith(false);
  });

  it("silences sound for two minutes but keeps the alarm on screen", () => {
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    fireEvent.click(screen.getByTestId("ward-enable-sound"));
    push(snapshot({ alarms: [alarm()] }));

    fireEvent.click(screen.getByTestId("ward-silence"));
    expect(sound.setUrgentRepeating).toHaveBeenLastCalledWith(false);
    expect(screen.getByTestId("ward-silence-countdown").textContent).toContain("left");
    expect(screen.getByTestId("ward-alarm-bar").textContent).toContain("Critical");
  });

  it("announces a new alarm to assistive technology", () => {
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    push(snapshot({ alarms: [alarm()] }));
    expect(screen.getByTestId("ward-announcer").textContent).toBe(
      "Critical alarm, Patient D: already significantly deviating when the ward started"
    );
  });

  it("tells the user when this browser cannot play sound", () => {
    sound.enable.mockReturnValue(false);
    renderWard();
    act(() => MockWebSocket.latest().emitOpen());
    fireEvent.click(screen.getByTestId("ward-enable-sound"));
    expect(screen.getByTestId("ward-sound-unavailable").textContent).toContain("not available");
  });
});
