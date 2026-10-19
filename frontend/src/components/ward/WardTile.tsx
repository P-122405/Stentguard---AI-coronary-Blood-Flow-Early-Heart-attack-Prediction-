/**
 * One patient card in the ward grid. The whole card is one button that opens that patient's
 * analysis, so it is keyboard operable without nested interactive controls. Every value shown
 * is read from the ward summary; the card computes no physics (see wardStatus.ts for the
 * display arithmetic).
 *
 * Reading order, top to bottom: who (name, ID, stent), how far from healthy (the deviation,
 * the largest number on the card), and how it has moved over the last minute (the sparkline).
 */
import type { WardPatient } from "../../api/wardTypes";
import { isUnacknowledged, tileStatusText } from "../../alarms/alarmRules";
import { BADGE_LABEL, badgeFor, deviationPct, formatDeviation, sparklineGeometry } from "../../wardStatus";

export interface WardTileProps {
  patient: WardPatient;
  onOpen: () => void;
}

/** Deviation from the healthy reference over the last minute, drawn as a plain SVG line with its 0% baseline. */
export function Sparkline({ deviations }: { deviations: number[] }) {
  const geometry = sparklineGeometry(deviations);
  if (geometry === null) return null;
  return (
    <svg className="ward-sparkline" viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true" focusable="false">
      <line className="ward-sparkline-baseline" x1="0" x2="100" y1={geometry.baselineY} y2={geometry.baselineY} />
      <polyline
        className="ward-sparkline-line"
        points={geometry.line}
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  );
}

export function WardTile({ patient, onOpen }: WardTileProps) {
  const alarm = patient.alarm;
  const badge = badgeFor(patient.status);
  const deviation = deviationPct(patient.pressure_drop_ratio);
  const deviations = patient.ratio_history.map((point) => (point.ratio - 1) * 100);
  const trend = patient.trend?.direction ? `Trend: ${patient.trend.direction}` : "No trend yet";
  return (
    <button
      type="button"
      className="ward-tile"
      data-badge={badge}
      data-alarm={alarm?.level ?? "none"}
      data-unacknowledged={isUnacknowledged(alarm) ? "true" : "false"}
      data-testid={`ward-tile-${patient.patient_id}`}
      onClick={onOpen}
    >
      <span className="ward-tile-top">
        <span className="ward-tile-id">
          <span className="ward-tile-name">{patient.name}</span>
          <span className="ward-tile-patient-id" title={patient.patient_id}>
            ID {patient.patient_id.slice(0, 8)}
          </span>
        </span>
        <span className="ward-tile-badge" data-badge={badge} data-testid={`ward-tile-badge-${patient.patient_id}`}>
          {BADGE_LABEL[badge]}
        </span>
      </span>

      <span className="ward-tile-stent">{patient.stent_model ?? "No stent recorded"}</span>

      <span className="ward-tile-deviation">
        <span className="ward-tile-deviation-value" data-testid={`ward-tile-deviation-${patient.patient_id}`}>
          {formatDeviation(deviation)}
        </span>
        <span className="ward-tile-deviation-label">vs healthy reference</span>
      </span>

      <Sparkline deviations={deviations} />

      <span className="ward-tile-foot">
        <span className="ward-tile-trend">
          {patient.status === null ? tileStatusText(patient) : trend}
        </span>
        {alarm?.acknowledged && <span className="ward-tile-acked">Alarm acknowledged</span>}
        {alarm?.doctor_notified_at && <span className="ward-chip">Doctor notified</span>}
        <span className="ward-tile-open">Open analysis</span>
      </span>
    </button>
  );
}
