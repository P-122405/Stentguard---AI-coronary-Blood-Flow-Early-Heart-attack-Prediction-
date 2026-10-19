/**
 * Acknowledge and notify-doctor for ward alarms, with one pending id and one error message.
 * Used by the ward view, the critical banner's host, and the patient detail view, so all three
 * behave the same way: the same request, the same "already cleared" message, the same disabled state.
 */
import { useState } from "react";

import { acknowledgeWardAlarm, notifyWardDoctor } from "../api/wardClient";
import type { WardAlarmView } from "../api/wardTypes";

export interface WardActions {
  pendingId: string | null;
  actionError: string | null;
  acknowledge: (alarm: WardAlarmView) => Promise<void>;
  notifyDoctor: (alarm: WardAlarmView) => Promise<void>;
  setActionError: (message: string | null) => void;
}

function clearedMessage(status: number | undefined, fallback: string): string {
  return status === 404 ? "That alarm has already cleared." : fallback;
}

export function useWardActions(): WardActions {
  const [pendingId, setPendingId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  async function acknowledge(alarm: WardAlarmView) {
    setPendingId(alarm.id);
    setActionError(null);
    const result = await acknowledgeWardAlarm(alarm.id);
    setPendingId(null);
    if (!result.ok) setActionError(clearedMessage(result.error.status, result.error.message));
  }

  async function notifyDoctor(alarm: WardAlarmView) {
    setPendingId(alarm.id);
    setActionError(null);
    const result = await notifyWardDoctor(alarm.id);
    setPendingId(null);
    if (!result.ok) setActionError(clearedMessage(result.error.status, result.error.message));
  }

  return { pendingId, actionError, acknowledge, notifyDoctor, setActionError };
}
