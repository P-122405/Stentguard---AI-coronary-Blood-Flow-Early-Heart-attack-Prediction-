/**
 * Simulated progression (time-compressed, synthetic): a stent's
 * effectiveness declining over a monitoring session along a prescribed
 * schedule -- a demonstration of in-stent restenosis as a schedule, not a
 * biological model, on an arbitrary compressed time scale. Every place
 * the progression appears carries this label.
 */
export const PROGRESSION_LABEL = "Simulated progression (time-compressed, synthetic)";

/** Mirrors the backend's `StentCreateRequest` bounds (backend/app/schemas/vessel.py). */
export const PROGRESSION_MIN_DURATION_S = 30;
export const PROGRESSION_MAX_DURATION_S = 3600;

export type ProgressionShape = "linear" | "sigmoid";

export interface ProgressionFields {
  progression_final_effectiveness?: number;
  progression_duration_s?: number;
  progression_shape?: ProgressionShape;
}

/** Parse the Add-stent form's optional progression inputs with the same
 * rules the backend enforces. Returns the request fields (empty when the
 * final effectiveness is left blank -- no progression) or an error message. */
export function parseProgression(
  finalText: string,
  durationText: string,
  shape: ProgressionShape,
  startEffectiveness: number
): ProgressionFields | string {
  if (finalText.trim() === "") return {};
  const final = Number.parseFloat(finalText);
  const duration = Number.parseFloat(durationText);
  if (!Number.isFinite(final) || final < 0 || final > 1) return "Final effectiveness must be between 0 and 1.";
  if (!(final < startEffectiveness)) return "Final effectiveness must be lower than the starting effectiveness.";
  if (!Number.isFinite(duration) || duration < PROGRESSION_MIN_DURATION_S || duration > PROGRESSION_MAX_DURATION_S) {
    return `Duration must be between ${PROGRESSION_MIN_DURATION_S} and ${PROGRESSION_MAX_DURATION_S} seconds.`;
  }
  return { progression_final_effectiveness: final, progression_duration_s: duration, progression_shape: shape };
}
