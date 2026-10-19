/**
 * The ward view: every patient with a deployed stent, monitored at once. From the top it shows
 * the controls, the critical banner (pinned, worst first), the warnings, the patient cards and
 * the alarm log. It is a simulated ward (synthetic patients, simulated alarms) and says so on
 * screen. It is not a clinical alarm system.
 *
 * The backend decides every alarm, including the hysteresis that keeps it from flickering
 * (backend/app/services/ward.py). This view only shows the alarms it is sent, plays sounds for
 * alarms it has not played for before, and lets a user acknowledge, notify a doctor, or mute.
 *
 * Sound: a warning plays one chime when it is raised. A critical alarm starts a repeating
 * urgent tone that runs until every critical alarm is acknowledged, or until the sound is muted.
 * Browsers only allow sound after a click, so "Start ward" unlocks it. If it is still blocked
 * the view shows "Sound off - click to enable". Mute silences sound only; alarms stay on screen.
 *
 * The tab title flashes while any alarm is unacknowledged, and a desktop notification is
 * shown for a new critical alarm when the tab is hidden and the user has allowed it.
 *
 * Clicking a card opens that patient's analysis attached to the running ward session
 * (no second simulation is started). The parent handles the switch through `onOpenPatient`.
 */
import { useEffect, useMemo, useRef, useState } from "react";

import { startWard, stopWard } from "../../api/wardClient";
import type { WardAlarmView, WardPatient } from "../../api/wardTypes";
import { WARD_DISCLAIMER } from "../../api/wardTypes";
import {
  LEVEL_LABEL,
  alarmRank,
  announcementFor,
  criticalStack,
  hasUnacknowledged,
  isUnacknowledged,
  newAlarms,
  shouldRepeatUrgentTone,
  sortWardTiles,
} from "../../alarms/alarmRules";
import { AlarmSound } from "../../alarms/alarmSound";
import { useWardActions } from "../../hooks/useWardActions";
import { useWardStream, type WardConnection } from "../../hooks/useWardStream";
import type { WardSnapshot } from "../../api/wardTypes";
import { AlarmLog } from "./AlarmLog";
import { WardInsightsStrip } from "./WardInsightsStrip";
import { CriticalBanner } from "./CriticalBanner";
import { WardTile } from "./WardTile";

/** What a card click hands to the patient view so it can attach to the ward's session. */
export interface WardAttachRequest {
  patientId: string;
  monitoringSessionId: string;
  simulationSessionId: string;
  label: string;
}

export interface WardViewProps {
  onOpenPatient: (request: WardAttachRequest) => void;
  /** Reports the number of unacknowledged alarms, so the header can show it. */
  onUnacknowledgedChange?: (count: number) => void;
  /** The app's shared ward stream. Omit it and the view opens its own. */
  stream?: { snapshot: WardSnapshot | null; connection: WardConnection };
}

const ALARM_TITLE = "ALARM - StentGuard";

function formatRaisedAt(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleTimeString();
}

function notificationPermissionNow(): NotificationPermission | "unsupported" {
  return "Notification" in window ? Notification.permission : "unsupported";
}

/** The warnings: amber, acknowledged here. Critical alarms are in the banner above. */
function AlarmBar({
  alarms,
  onAcknowledge,
  pendingId,
}: {
  alarms: WardAlarmView[];
  onAcknowledge: (alarm: WardAlarmView) => void;
  pendingId: string | null;
}) {
  return (
    <section className="ward-alarm-bar" aria-label="Active warnings" data-testid="ward-alarm-bar">
      {alarms.length === 0 ? (
        <p className="ward-alarm-none" data-testid="ward-no-alarms">
          No active warnings.
        </p>
      ) : (
        <ul className="ward-alarm-list">
          {alarms.map((alarm) => (
            <li key={alarm.id} className="ward-alarm" data-level={alarm.level} data-testid={`ward-alarm-${alarm.id}`}>
              <span className="ward-alarm-level">{LEVEL_LABEL[alarm.level]}</span>
              <span className="ward-alarm-text">
                <strong>{alarm.patient_name}</strong>: {alarm.cause}
                <span className="ward-alarm-time"> raised {formatRaisedAt(alarm.raised_at)}</span>
              </span>
              {alarm.acknowledged ? (
                <span className="ward-alarm-acked">Acknowledged</span>
              ) : (
                <button
                  type="button"
                  className="btn btn-primary"
                  onClick={() => onAcknowledge(alarm)}
                  disabled={pendingId === alarm.id}
                  aria-label={`Acknowledge warning for ${alarm.patient_name}`}
                >
                  Acknowledge
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function WardView({ onOpenPatient, onUnacknowledgedChange, stream }: WardViewProps) {
  // The app passes its shared stream in; without one this view opens its own.
  const ownStream = useWardStream({ enabled: stream === undefined });
  const { snapshot, connection } = stream ?? ownStream;
  const alarms = useMemo(() => snapshot?.alarms ?? [], [snapshot]);
  const log = useMemo(() => snapshot?.log ?? [], [snapshot]);
  const running = snapshot?.running ?? false;
  const tiles = useMemo(() => sortWardTiles(snapshot?.patients ?? []), [snapshot]);
  const critical = useMemo(() => criticalStack(alarms, snapshot?.patients ?? []), [alarms, snapshot]);
  const warnings = useMemo(() => alarms.filter((alarm) => alarm.level === "warning"), [alarms]);
  const anyUnacknowledged = hasUnacknowledged(alarms);
  const unacknowledgedCount = alarms.filter((alarm) => isUnacknowledged(alarm)).length;

  const [sound] = useState(() => new AlarmSound());
  const [soundOn, setSoundOn] = useState(false);
  const [soundUnavailable, setSoundUnavailable] = useState(false);
  const [muted, setMuted] = useState(false);
  const [clock, setClock] = useState(() => Date.now());
  const [permission, setPermission] = useState(notificationPermissionNow);
  const [busy, setBusy] = useState<"start" | "stop" | null>(null);
  const { pendingId, actionError, acknowledge: handleAcknowledge, notifyDoctor: handleNotifyDoctor, setActionError } =
    useWardActions();
  const [announcement, setAnnouncement] = useState({ id: 0, text: "" });

  const seenRef = useRef<Set<string>>(new Set());
  const baseTitleRef = useRef(document.title);

  useEffect(() => () => sound.dispose(), [sound]);

  // Tell the parent how many alarms need attention, for the header badge.
  useEffect(() => {
    onUnacknowledgedChange?.(unacknowledgedCount);
  }, [unacknowledgedCount, onUnacknowledgedChange]);

  // The clock drives the elapsed times in the banner.
  useEffect(() => {
    const id = setInterval(() => setClock(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  // Sound and notifications for alarms this page has not seen before.
  useEffect(() => {
    const fresh = newAlarms(alarms, seenRef.current);
    if (fresh.length === 0) return;
    for (const alarm of fresh) seenRef.current.add(alarm.id);

    const mostSevere = [...fresh].sort((a, b) => alarmRank(b) - alarmRank(a))[0];
    setAnnouncement((prev) => ({ id: prev.id + 1, text: announcementFor(mostSevere) }));

    if (soundOn && !muted && fresh.some((alarm) => alarm.level === "warning")) {
      sound.playChime("warning");
    }
    const newCritical = fresh.find((alarm) => alarm.level === "critical");
    if (newCritical && document.hidden && permission === "granted") {
      try {
        new Notification("StentGuard critical alarm (simulated)", { body: announcementFor(newCritical), tag: newCritical.id });
      } catch {
        // Notifications can be blocked at the OS level; the on-screen alarm is still shown.
      }
    }
  }, [alarms, sound, soundOn, muted, permission]);

  // The repeating urgent tone follows the state: on while an unacknowledged critical exists and sound is not muted.
  const repeatUrgent = soundOn && shouldRepeatUrgentTone(alarms, muted);
  useEffect(() => {
    sound.setUrgentRepeating(repeatUrgent);
  }, [repeatUrgent, sound]);

  // Tab title flash while any alarm is unacknowledged. The base title is restored when it stops.
  useEffect(() => {
    if (!anyUnacknowledged) return;
    const base = baseTitleRef.current;
    let flagOn = false;
    const id = setInterval(() => {
      flagOn = !flagOn;
      document.title = flagOn ? `(!) ${ALARM_TITLE}` : base;
    }, 1000);
    return () => {
      clearInterval(id);
      document.title = base;
    };
  }, [anyUnacknowledged]);

  function enableSound() {
    const ok = sound.enable();
    setSoundOn(ok);
    setSoundUnavailable(!ok);
  }

  async function enableNotifications() {
    try {
      setPermission(await Notification.requestPermission());
    } catch {
      setPermission("unsupported");
    }
  }

  async function handleStart() {
    // A click is a user gesture: this is where the browser lets the alarm sound start.
    if (!soundOn) enableSound();
    setBusy("start");
    setActionError(null);
    const result = await startWard();
    setBusy(null);
    if (!result.ok) setActionError(result.error.message);
  }

  async function handleStop() {
    setBusy("stop");
    setActionError(null);
    const result = await stopWard();
    setBusy(null);
    if (!result.ok) setActionError(result.error.message);
  }

  /** Opens a patient's detail view, attached to the ward session. Used by the cards and the insights strip. */
  function openPatient(patient: WardPatient) {
    if (!patient.monitoring_session_id || !patient.simulation_session_id) return;
    onOpenPatient({
      patientId: patient.patient_id,
      monitoringSessionId: patient.monitoring_session_id,
      simulationSessionId: patient.simulation_session_id,
      label: patient.name,
    });
  }

  const connectionText = connection === "open" ? "Live" : connection === "connecting" ? "Connecting..." : "Reconnecting...";
  const thresholds = snapshot?.thresholds;

  return (
    <section className="ward" aria-labelledby="ward-title" data-testid="ward-view">
      <div className="card ward-header">
        <div className="card-header">
          <h2 id="ward-title">Ward</h2>
          <span className="tag" data-testid="ward-simulated-label">
            Simulated
          </span>
        </div>
        <p className="ward-disclaimer" data-testid="ward-disclaimer">
          {WARD_DISCLAIMER}
        </p>
        {thresholds && (
          <p className="ward-thresholds" data-testid="ward-thresholds">
            Warning above +{thresholds.warning_deviation_pct}% deviation from the healthy reference, critical above +
            {thresholds.critical_deviation_pct}%. An alarm clears after {thresholds.clear_after_s} s of improvement.
          </p>
        )}
        <p className="ward-status" data-testid="ward-status" role="status">
          {running ? `Monitoring ${snapshot?.patients.length ?? 0} patients` : "Not running"} &middot; {connectionText}
        </p>

        <div className="ward-controls">
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleStart}
            disabled={running || busy !== null}
            data-testid="ward-start"
          >
            Start ward
          </button>
          <button
            type="button"
            className="btn btn-danger"
            onClick={handleStop}
            disabled={!running || busy !== null}
            data-testid="ward-stop"
          >
            Stop ward
          </button>

          {!soundOn && !soundUnavailable && (
            <button type="button" className="btn ward-sound-off" onClick={enableSound} data-testid="ward-enable-sound">
              Sound off – click to enable
            </button>
          )}
          {soundOn && (
            <button
              type="button"
              className="btn"
              aria-pressed={muted}
              onClick={() => setMuted((value) => !value)}
              data-testid="ward-mute"
            >
              {muted ? "Unmute sound" : "Mute sound"}
            </button>
          )}
          {soundOn && muted && (
            <span className="ward-note" data-testid="ward-muted-note">
              Sound muted. Alarms stay on screen.
            </span>
          )}
          {soundUnavailable && (
            <span className="ward-note" data-testid="ward-sound-unavailable">
              Alarm sound is not available in this browser. Alarms still show on screen.
            </span>
          )}
          {permission === "default" && (
            <button type="button" className="btn" onClick={enableNotifications} data-testid="ward-enable-notifications">
              Enable desktop alerts
            </button>
          )}
        </div>

        {actionError && (
          <div role="alert" className="alert state-message" data-testid="ward-error">
            {actionError}
          </div>
        )}
      </div>

      <CriticalBanner
        alarms={critical}
        patients={snapshot?.patients ?? []}
        now={clock}
        onAcknowledge={handleAcknowledge}
        onNotifyDoctor={handleNotifyDoctor}
        pendingId={pendingId}
      />

      <AlarmBar alarms={warnings} onAcknowledge={handleAcknowledge} pendingId={pendingId} />
      <WardInsightsStrip patients={snapshot?.patients ?? []} alarms={alarms} nowMs={clock} onOpen={openPatient} />
      <div className="visually-hidden" aria-live="assertive" data-testid="ward-announcer">
        {announcement.text}
      </div>

      {tiles.length > 0 ? (
        <ul className="ward-grid" aria-label="Patients in the ward" data-testid="ward-grid">
          {tiles.map((patient) => (
            <li key={patient.patient_id}>
              <WardTile
                patient={patient}
                onOpen={() => {
                  if (!patient.monitoring_session_id || !patient.simulation_session_id) return;
                  onOpenPatient({
                    patientId: patient.patient_id,
                    monitoringSessionId: patient.monitoring_session_id,
                    simulationSessionId: patient.simulation_session_id,
                    label: patient.name,
                  });
                }}
              />
            </li>
          ))}
        </ul>
      ) : (
        <p className="state-message" data-testid="ward-empty">
          {snapshot === null
            ? connection === "closed"
              ? "Cannot reach the ward. Check that the backend is running. Retrying..."
              : "Connecting to the ward..."
            : running
              ? "Starting the ward. Each patient appears when its first reading arrives."
              : "The ward is not running. Start it to monitor every patient with a deployed stent."}
        </p>
      )}

      <AlarmLog
        entries={log}
        thresholds={snapshot?.thresholds ?? null}
        onAcknowledge={handleAcknowledge}
        pendingId={pendingId}
      />
    </section>
  );
}
