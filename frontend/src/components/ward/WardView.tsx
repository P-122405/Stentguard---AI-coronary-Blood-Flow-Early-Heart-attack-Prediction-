/**
 * The ward view: every patient with a deployed stent, monitored at once, with one alarm
 * bar for all active alarms. It is a simulated ward (synthetic patients, simulated alarms)
 * and says so on screen. It is not a clinical alarm system.
 *
 * The backend decides every alarm (backend/app/services/ward.py). This view only shows the
 * alarms it is sent, plays sounds for alarms it has not played for before, and lets a user
 * acknowledge or silence them.
 *
 * Sound: a warning plays one chime when it is raised. A critical alarm starts a repeating
 * urgent tone that runs until it is acknowledged or the sound is silenced. Browsers need a
 * click before sound is allowed, so the first alarm sound waits for "Enable alarm sound".
 * Silencing mutes sound only, for two minutes; the alarms stay on screen.
 *
 * The tab title flashes while any alarm is unacknowledged, and a desktop notification is
 * shown for a new critical alarm when the tab is hidden and the user has allowed it.
 *
 * Clicking a tile opens that patient's analysis attached to the running ward session
 * (no second simulation is started). The parent handles the switch through `onOpenPatient`.
 */
import { useEffect, useMemo, useRef, useState } from "react";

import { acknowledgeWardAlarm, startWard, stopWard } from "../../api/wardClient";
import type { WardAlarmView } from "../../api/wardTypes";
import { WARD_DISCLAIMER } from "../../api/wardTypes";
import {
  LEVEL_LABEL,
  SILENCE_DURATION_MS,
  alarmRank,
  announcementFor,
  hasUnacknowledged,
  isSilenced,
  newAlarms,
  shouldRepeatUrgentTone,
  silenceRemainingSeconds,
  sortWardTiles,
} from "../../alarms/alarmRules";
import { AlarmSound } from "../../alarms/alarmSound";
import { useWardStream } from "../../hooks/useWardStream";
import { WardTile } from "./WardTile";

/** What a tile click hands to the patient view so it can attach to the ward's session. */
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
}

const ALARM_TITLE = "ALARM - StentGuard";
const SILENCE_MINUTES = SILENCE_DURATION_MS / 60_000;

function formatRaisedAt(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleTimeString();
}

function notificationPermissionNow(): NotificationPermission | "unsupported" {
  return "Notification" in window ? Notification.permission : "unsupported";
}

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
    <section className="ward-alarm-bar" aria-label="Active alarms" data-testid="ward-alarm-bar">
      {alarms.length === 0 ? (
        <p className="ward-alarm-none" data-testid="ward-no-alarms">
          No active alarms.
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
                  aria-label={`Acknowledge ${LEVEL_LABEL[alarm.level].toLowerCase()} alarm for ${alarm.patient_name}`}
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

export function WardView({ onOpenPatient, onUnacknowledgedChange }: WardViewProps) {
  const { snapshot, connection } = useWardStream();
  const alarms = useMemo(() => snapshot?.alarms ?? [], [snapshot]);
  const running = snapshot?.running ?? false;
  const tiles = useMemo(() => sortWardTiles(snapshot?.patients ?? []), [snapshot]);
  const anyUnacknowledged = hasUnacknowledged(alarms);
  const unacknowledgedCount = alarms.filter((alarm) => !alarm.acknowledged).length;

  const [sound] = useState(() => new AlarmSound());
  const [soundOn, setSoundOn] = useState(false);
  const [soundUnavailable, setSoundUnavailable] = useState(false);
  const [silencedUntil, setSilencedUntil] = useState<number | null>(null);
  const [clock, setClock] = useState(() => Date.now());
  const [permission, setPermission] = useState(notificationPermissionNow);
  const [busy, setBusy] = useState<"start" | "stop" | null>(null);
  const [pendingAckId, setPendingAckId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState({ id: 0, text: "" });

  const seenRef = useRef<Set<string>>(new Set());
  const baseTitleRef = useRef(document.title);

  useEffect(() => () => sound.dispose(), [sound]);

  // Tell the parent how many alarms need attention, for the header badge.
  useEffect(() => {
    onUnacknowledgedChange?.(unacknowledgedCount);
  }, [unacknowledgedCount, onUnacknowledgedChange]);

  // While silenced, re-check once a second so the countdown and the end of the silence both happen on time.
  useEffect(() => {
    if (silencedUntil === null) return;
    const id = setInterval(() => {
      const now = Date.now();
      setClock(now);
      if (now >= silencedUntil) setSilencedUntil(null);
    }, 1000);
    return () => clearInterval(id);
  }, [silencedUntil]);

  // Sound and notifications for alarms this page has not seen before.
  useEffect(() => {
    const fresh = newAlarms(alarms, seenRef.current);
    if (fresh.length === 0) return;
    for (const alarm of fresh) seenRef.current.add(alarm.id);

    const mostSevere = [...fresh].sort((a, b) => alarmRank(b) - alarmRank(a))[0];
    setAnnouncement((prev) => ({ id: prev.id + 1, text: announcementFor(mostSevere) }));

    const silenced = isSilenced(silencedUntil, Date.now());
    if (soundOn && !silenced && fresh.some((alarm) => alarm.level === "warning")) {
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
  }, [alarms, sound, soundOn, silencedUntil, permission]);

  // The repeating urgent tone follows the state: on while an unacknowledged critical exists and sound is not silenced.
  const repeatUrgent = soundOn && shouldRepeatUrgentTone(alarms, silencedUntil, clock);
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

  function silenceSound() {
    const now = Date.now();
    setClock(now);
    setSilencedUntil(now + SILENCE_DURATION_MS);
  }

  async function enableNotifications() {
    try {
      setPermission(await Notification.requestPermission());
    } catch {
      setPermission("unsupported");
    }
  }

  async function handleStart() {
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

  async function handleAcknowledge(alarm: WardAlarmView) {
    setPendingAckId(alarm.id);
    setActionError(null);
    const result = await acknowledgeWardAlarm(alarm.id);
    setPendingAckId(null);
    if (!result.ok) {
      setActionError(result.error.status === 404 ? "That alarm has already cleared." : result.error.message);
    }
  }

  const silenced = silencedUntil !== null && isSilenced(silencedUntil, clock);
  const connectionText = connection === "open" ? "Live" : connection === "connecting" ? "Connecting..." : "Reconnecting...";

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
            <button type="button" className="btn" onClick={enableSound} data-testid="ward-enable-sound">
              Enable alarm sound
            </button>
          )}
          {soundUnavailable && (
            <span className="ward-note" data-testid="ward-sound-unavailable">
              Alarm sound is not available in this browser. Alarms still show on screen.
            </span>
          )}
          {soundOn && !silenced && alarms.length > 0 && (
            <button type="button" className="btn" onClick={silenceSound} data-testid="ward-silence">
              Silence all for {SILENCE_MINUTES} minutes
            </button>
          )}
          {soundOn && silenced && silencedUntil !== null && (
            <>
              <span className="ward-note" data-testid="ward-silence-countdown">
                Sound silenced: {silenceRemainingSeconds(silencedUntil, clock)} s left. Alarms stay on screen.
              </span>
              <button type="button" className="btn" onClick={() => setSilencedUntil(null)} data-testid="ward-unsilence">
                Turn sound back on
              </button>
            </>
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

      <AlarmBar alarms={alarms} onAcknowledge={handleAcknowledge} pendingId={pendingAckId} />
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
    </section>
  );
}
