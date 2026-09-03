/**
 * Core Phase 1 frontend foundation: displays a monitoring session's
 * event history (`GET /monitoring/sessions/{id}/events`). Purely
 * presentational, same boundary convention as `PatientHeader`.
 *
 * `severity` styling is intentionally minimal (no color-coded
 * alerting UI yet) -- Core Phase 1 scope is the read path and the
 * component's existence, not an alerting/triage design, which belongs
 * to a later Core phase once real events are actually being recorded
 * (see `backend.app.schemas.monitoring`'s docstring: nothing in this
 * codebase calls `record_event` outside tests yet).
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
