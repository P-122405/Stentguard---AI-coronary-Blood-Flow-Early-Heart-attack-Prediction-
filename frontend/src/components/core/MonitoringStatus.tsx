/**
 * Core Phase 1 frontend foundation: a small status badge for a
 * `MonitoringSession`'s lifecycle (`created` / `running` / `stopped`).
 * Purely presentational -- no API knowledge, no `useSimulation()`
 * knowledge (mirrors the MVP `VesselCanvas`/`MetricsPanel` component
 * boundary convention exactly: display-only, given data as props).
 *
 * Reuses the existing `.status-badge`/`.chip-dot` classes from
 * `index.css` (already part of the frozen MVP design system) rather
 * than inventing a second status-badge style -- not yet wired to a
 * `data-status` color for `created`, which falls back to the same
 * neutral style `index.css` already gives an unrecognized status.
 */
import type { MonitoringSessionStatus } from "../../api/coreTypes";

export interface MonitoringStatusProps {
  status: MonitoringSessionStatus;
}

export function MonitoringStatus({ status }: MonitoringStatusProps) {
  return (
    <span className="status-badge" data-status={status} data-testid="monitoring-status">
      <span className="chip-dot" />
      {`${status.charAt(0).toUpperCase()}${status.slice(1)}`}
    </span>
  );
}
