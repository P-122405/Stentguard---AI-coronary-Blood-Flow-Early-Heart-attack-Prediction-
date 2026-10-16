/**
 * One patient in the ward grid. The whole tile is one button that opens that patient's
 * analysis, so it is keyboard operable without nested interactive controls. Every value
 * shown is read from the ward summary; the tile computes no physics.
 */
import type { WardPatient, WardRatioPoint } from "../../api/wardTypes";
import { LEVEL_LABEL, isUnacknowledged, tileStatusText } from "../../alarms/alarmRules";

export interface WardTileProps {
  patient: WardPatient;
  onOpen: () => void;
}

/** The pressure drop ratio over the last minute, drawn as a plain SVG line. Display only. */
export function Sparkline({ points }: { points: WardRatioPoint[] }) {
  if (points.length < 2) return null;
  const values = points.map((p) => p.ratio);
  const min = Math.min(...values);
  const span = Math.max(...values) - min || 1;
  const coords = points
    .map((p, i) => {
      const x = (i / (points.length - 1)) * 100;
      const y = 22 - ((p.ratio - min) / span) * 20;
      return `${x.toFixed(2)},${y.toFixed(2)}`;
    })
    .join(" ");
  return (
    <svg className="ward-sparkline" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true" focusable="false">
      <polyline points={coords} fill="none" stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

export function WardTile({ patient, onOpen }: WardTileProps) {
  const alarm = patient.alarm;
  const narrowing = patient.narrowing_pct === null ? "--" : `${patient.narrowing_pct.toFixed(0)}% narrowing`;
  const flow = patient.ml?.flow_state ?? "--";
  const trend = patient.trend?.direction
    ? `Trend: ${patient.trend.direction}${
        patient.trend.seconds_to_next_threshold !== null
          ? `, about ${Math.round(patient.trend.seconds_to_next_threshold)} s to next threshold`
          : ""
      }`
    : "No trend yet";
  return (
    <button
      type="button"
      className="ward-tile"
      data-alarm={alarm?.level ?? "none"}
      data-unacknowledged={isUnacknowledged(alarm) ? "true" : "false"}
      data-testid={`ward-tile-${patient.patient_id}`}
      onClick={onOpen}
    >
      <span className="ward-tile-top">
        <span className="ward-tile-name">{patient.name}</span>
        {alarm && (
          <span className="ward-tile-alarm" data-level={alarm.level}>
            {LEVEL_LABEL[alarm.level]}
            {alarm.acknowledged ? ", acknowledged" : ""}
          </span>
        )}
      </span>
      <span className="ward-tile-status">{tileStatusText(patient)}</span>
      <span className="ward-tile-metrics">
        <span>{narrowing}</span>
        <span>Flow: {flow}</span>
      </span>
      <span className="ward-tile-trend">{trend}</span>
      <Sparkline points={patient.ratio_history} />
      <span className="ward-tile-open">Open analysis</span>
    </button>
  );
}
