/**
 * Core Phase 1 frontend foundation: displays a monitoring session's
 * event history (`GET /monitoring/sessions/{id}/events`). Purely
 * presentational, same boundary convention as `PatientHeader`.
 *
 * `severity` styling is intentionally minimal (no color-coded
 * alerting UI yet) -- Core Phase 1 scope is the read path and the
 * component's existence, not an alerting/triage design. Real events do
 * exist for a clinically-linked session: the WS stream's own
 * `_record_monitoring_snapshot` (`backend/app/services/
 * simulation_stream.py`) writes a `flow_state_severe` row on each
 * transition into that class -- this component just displays whatever
 * `GET /monitoring/sessions/{id}/events` returns, real or empty.
 */
import type { MonitoringEvent } from "../../api/coreTypes";

export interface EventTimelineProps {
  events: MonitoringEvent[];
}

export function EventTimeline({ events }: EventTimelineProps) {
  return (
    <section aria-label="Event timeline" className="card" data-testid="event-timeline">
      <h2>Events</h2>
      {events.length === 0 ? (
        <p className="ml-placeholder" data-testid="event-timeline-empty">
          No events recorded for this session.
        </p>
      ) : (
        <ul className="chart-legend" style={{ flexDirection: "column", alignItems: "flex-start", gap: "0.5rem" }}>
          {events.map((event) => (
            <li key={event.event_id} data-testid="event-timeline-item">
              <strong>{event.event_type}</strong> ({event.severity}) -- {event.message}
              {event.resolved ? " [resolved]" : ""}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
