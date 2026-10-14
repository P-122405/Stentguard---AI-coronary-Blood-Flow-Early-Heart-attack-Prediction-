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

/** Newest first: by `recorded_at`, ties broken by the backend's own
 * (oldest-first) order reversed. */
export function newestFirst(events: MonitoringEvent[]): MonitoringEvent[] {
  return events
    .map((event, index) => ({ event, index }))
    .sort((a, b) => (a.event.recorded_at === b.event.recorded_at ? b.index - a.index : a.event.recorded_at < b.event.recorded_at ? 1 : -1))
    .map(({ event }) => event);
}

/** "14:05:09 UTC" from the backend's ISO timestamp. */
export function eventTime(recordedAt: string): string {
  const match = /T(\d{2}:\d{2}:\d{2})/.exec(recordedAt);
  return match ? `${match[1]} UTC` : recordedAt;
}

export function EventTimeline({ events }: EventTimelineProps) {
  return (
    <section aria-label="Event timeline" className="card" data-testid="event-timeline">
      <h2>Events</h2>
      {events.length === 0 ? (
        <p className="ml-placeholder" data-testid="event-timeline-empty">
          No events yet. Events appear here when the stream reports a change in status.
        </p>
      ) : (
        <ul className="chart-legend" style={{ flexDirection: "column", alignItems: "flex-start", gap: "0.5rem" }}>
          {newestFirst(events).map((event) => (
            <li key={event.event_id} data-testid="event-timeline-item" data-event-type={event.event_type}>
              <time dateTime={event.recorded_at} className="event-time">
                {eventTime(event.recorded_at)}
              </time>{" "}
              <strong>{event.event_type}</strong> ({event.severity}) -- {event.message}
              {event.resolved ? " [resolved]" : ""}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
