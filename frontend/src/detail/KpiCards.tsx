/**
 * The six KPI cards above the detail chart. They describe the pressure drop, the signal that sets
 * the status, so they stay the same whichever metric the chart shows. The numbers come from
 * `computeKpis` in series.ts.
 */
import { formatElapsed } from "../components/ComparisonPanel";
import type { WardThresholds } from "../api/wardTypes";
import { criticalLabel, warningLabel } from "../thresholdLabels";
import { BADGE_LABEL, badgeFor, formatDeviation } from "../wardStatus";
import { type KpiValues, TREND_ARROW, KPI_CURRENT_SPAN_S, KPI_TREND_SPAN_S } from "./series";

export interface KpiCardsProps {
  kpis: KpiValues;
  thresholds: WardThresholds;
}

function mmHg(value: number | null): string {
  return value === null ? "--" : `${value.toFixed(1)} mmHg`;
}

export function KpiCards({ kpis, thresholds }: KpiCardsProps) {
  const trendText =
    kpis.trend === null
      ? `Needs ${KPI_TREND_SPAN_S} s of history`
      : `${kpis.trend.direction} (${kpis.trend.change >= 0 ? "+" : ""}${kpis.trend.change.toFixed(2)} mmHg)`;

  return (
    <dl className="kpi-grid" data-testid="kpi-cards">
      <div className="kpi-card" data-testid="kpi-current">
        <dt>Current pressure drop</dt>
        <dd>{mmHg(kpis.current)}</dd>
        <small>Mean of the last {KPI_CURRENT_SPAN_S} s</small>
      </div>
      <div className="kpi-card" data-testid="kpi-baseline">
        <dt>Healthy baseline</dt>
        <dd>{mmHg(kpis.baseline)}</dd>
        <small>Same {KPI_CURRENT_SPAN_S} s, healthy reference</small>
      </div>
      <div className="kpi-card" data-testid="kpi-deviation">
        <dt>Deviation from healthy</dt>
        <dd>{kpis.deviationPct === null ? "--" : formatDeviation(kpis.deviationPct)}</dd>
        <small>
          {warningLabel(thresholds)}. {criticalLabel(thresholds)}.
        </small>
      </div>
      <div className="kpi-card" data-testid="kpi-trend">
        <dt>Trend, last {KPI_TREND_SPAN_S} s</dt>
        <dd>
          {kpis.trend === null ? (
            "--"
          ) : (
            <span className="kpi-arrow" data-direction={kpis.trend.direction} aria-hidden="true">
              {TREND_ARROW[kpis.trend.direction]}
            </span>
          )}
        </dd>
        <small>{trendText}</small>
      </div>
      <div className="kpi-card" data-testid="kpi-status-time">
        <dt>Time in current status</dt>
        <dd>{kpis.statusSeconds === null ? "--" : formatElapsed(kpis.statusSeconds)}</dd>
        <small>{kpis.status === null ? "Waiting for a reading" : BADGE_LABEL[badgeFor(kpis.status)]}</small>
      </div>
      <div className="kpi-card" data-testid="kpi-since-alarm">
        <dt>Time since last alarm</dt>
        <dd>{kpis.sinceLastAlarmS === null ? "None" : formatElapsed(kpis.sinceLastAlarmS)}</dd>
        <small>{kpis.sinceLastAlarmS === null ? "No alarm logged this run" : "Newest alarm for this patient"}</small>
      </div>
    </dl>
  );
}
