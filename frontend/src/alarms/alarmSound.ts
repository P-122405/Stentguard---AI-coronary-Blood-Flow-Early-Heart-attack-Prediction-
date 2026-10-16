/**
 * Alarm tones, made with the Web Audio API (no audio files, no library).
 *
 * Browsers only allow sound after a user gesture, so the audio context is created by
 * `enable()`, which the "Enable alarm sound" button calls. Until then every call here
 * does nothing, and the alarm stays visible on screen. Where Web Audio is missing the
 * sound is simply unavailable; `enable()` then returns false and the UI says so.
 *
 * Two sounds:
 * - warning: two short mid-pitch chimes, once per new warning.
 * - critical: three quick high beeps, repeated every URGENT_REPEAT_MS while an
 *   unacknowledged critical alarm exists (the caller decides when to start and stop).
 */

export type AlarmTone = "warning" | "critical";

export const URGENT_REPEAT_MS = 1500;

interface Beep {
  /** Seconds after the chime starts. */
  at: number;
  frequencyHz: number;
  durationS: number;
}

const TONE_PATTERNS: Record<AlarmTone, Beep[]> = {
  warning: [
    { at: 0, frequencyHz: 660, durationS: 0.2 },
    { at: 0.35, frequencyHz: 660, durationS: 0.2 },
  ],
  critical: [
    { at: 0, frequencyHz: 1000, durationS: 0.15 },
    { at: 0.25, frequencyHz: 1000, durationS: 0.15 },
    { at: 0.5, frequencyHz: 1000, durationS: 0.15 },
  ],
};

/** Returns a new audio context, or null when this browser has no Web Audio. */
export type ContextFactory = () => AudioContext | null;

export function defaultContextFactory(): AudioContext | null {
  const Ctor = window.AudioContext ?? (window as Window & { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  return Ctor ? new Ctor() : null;
}

export class AlarmSound {
  private context: AudioContext | null = null;
  private repeatTimer: ReturnType<typeof setInterval> | null = null;

  constructor(private readonly createContext: ContextFactory = defaultContextFactory) {}

  /** Creates (or resumes) the audio context. Call from a click. Returns false when sound is unavailable. */
  enable(): boolean {
    try {
      if (this.context === null) this.context = this.createContext();
      if (this.context === null) return false;
      if (this.context.state === "suspended") void this.context.resume();
      return true;
    } catch {
      this.context = null;
      return false;
    }
  }

  playChime(tone: AlarmTone): void {
    const ctx = this.context;
    if (ctx === null) return;
    try {
      for (const beep of TONE_PATTERNS[tone]) {
        this.beep(ctx, ctx.currentTime + beep.at, beep.frequencyHz, beep.durationS);
      }
    } catch {
      // A failed tone must never break the ward view.
    }
  }

  /** Starts (on=true) or stops the repeating urgent tone. Idempotent. */
  setUrgentRepeating(on: boolean): void {
    if (on && this.repeatTimer === null && this.context !== null) {
      this.playChime("critical");
      this.repeatTimer = setInterval(() => this.playChime("critical"), URGENT_REPEAT_MS);
    } else if (!on && this.repeatTimer !== null) {
      clearInterval(this.repeatTimer);
      this.repeatTimer = null;
    }
  }

  dispose(): void {
    this.setUrgentRepeating(false);
    const ctx = this.context;
    this.context = null;
    if (ctx !== null && ctx.state !== "closed") void ctx.close();
  }

  private beep(ctx: AudioContext, when: number, frequencyHz: number, durationS: number): void {
    const oscillator = ctx.createOscillator();
    const gain = ctx.createGain();
    oscillator.type = "square";
    oscillator.frequency.value = frequencyHz;
    gain.gain.setValueAtTime(0.0001, when);
    gain.gain.exponentialRampToValueAtTime(0.15, when + 0.01);
    gain.gain.exponentialRampToValueAtTime(0.0001, when + durationS);
    oscillator.connect(gain);
    gain.connect(ctx.destination);
    oscillator.start(when);
    oscillator.stop(when + durationS + 0.02);
  }
}
