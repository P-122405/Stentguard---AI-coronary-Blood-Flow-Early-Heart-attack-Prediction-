/**
 * Core Phase 1 frontend foundation: displays one `MonitoringSession`'s
 * identity/lifecycle fields (Core Phase 1 frontend structure:
 * "MONITORING SESSION", fourth in the hierarchy). Purely
 * presentational, same boundary convention as `PatientHeader`.
 *
 * Named `MonitoringSessionSummary`, not the Core Phase 1 request's
 * suggested "MonitoringSession", to avoid colliding with the
 * `MonitoringSession` TypeScript type (`api/coreTypes.ts`) this file
 * necessarily imports -- the `*Summary` suffix also matches
 * `ProcedureSummary`/`VesselSummary`'s own naming.
 */
import type { MonitoringSession } from "../../api/coreTypes";
import { MonitoringStatus } from "./MonitoringStatus";

export interface MonitoringSessionSummaryProps {
  session: MonitoringSession | null;
}

export function MonitoringSessionSummary({ session }: MonitoringSessionSummaryProps) {
  return (
    <section aria-label="Monitoring session" className="card" data-testid="monitoring-session-summary">
      <div className="card-header">
        <h2>Monitoring Session</h2>
        {session && <MonitoringStatus status={session.status} />}
      </div>
      {session ? (
        <dl className="session-meta">
          <div className="session-meta-item">
            <dt>Session ID</dt>
            <dd data-testid="monitoring-session-id">{session.session_id}</dd>
          </div>
          <div className="session-meta-item">
            <dt>Scenario</dt>
            <dd>{session.scenario_id ?? "--"}</dd>
          </div>
          <div className="session-meta-item">
            <dt>Started</dt>
            <dd>{session.started_at ?? "--"}</dd>
          </div>
          <div className="session-meta-item">
            <dt>Ended</dt>
            <dd>{session.ended_at ?? "--"}</dd>
          </div>
        </dl>
      ) : (
        <p className="ml-placeholder" data-testid="monitoring-session-summary-empty">
          No monitoring session selected.
        </p>
      )}
    </section>
  );
}
