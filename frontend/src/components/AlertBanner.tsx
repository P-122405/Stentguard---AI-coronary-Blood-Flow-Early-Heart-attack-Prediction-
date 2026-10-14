/**
 * Live alerts: one banner per overall-status change seen during the
 * session (`useSessionTrace().statusChanges`), newest first, each kept
 * until the user dismisses it. Each banner is announced to screen readers
 * (`role="alert"`) and conveys the new level by icon, wording and border
 * pattern as well as colour: "deviating" has a single solid border and one
 * "!", "significantly deviating" a double border and "!!", a return to the
 * healthy range a dashed border and a check mark.
 *
 * The status comes from synthetic, non-clinical thresholds on a simulated
 * comparison -- these are demonstration alerts, not clinical alarms.
 */
import type { ComparisonStatus } from "../api/types";
import type { StatusChange } from "../hooks/useSessionTrace";
import { formatElapsed, StatusIcon } from "./ComparisonPanel";

const LEVEL: Record<ComparisonStatus, string> = {
  "within healthy range": "healthy",
  deviating: "deviating",
  "significantly deviating": "significant",
};

const HEADLINE: Record<ComparisonStatus, string> = {
  "within healthy range": "Back within healthy range",
  deviating: "Now deviating from the healthy reference",
  "significantly deviating": "Now significantly deviating from the healthy reference",
};

export function alertKey(change: StatusChange): string {
  return `${change.t}-${change.from}-${change.to}`;
}

/** "14:05:09" from an ISO timestamp, in the viewer's time zone. */
function clockTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleTimeString([], { hour12: false });
}

export interface AlertBannerProps {
  changes: StatusChange[];
  dismissed: ReadonlySet<string>;
  onDismiss: (key: string) => void;
}

export function AlertBanner({ changes, dismissed, onDismiss }: AlertBannerProps) {
  const visible = changes.filter((change) => !dismissed.has(alertKey(change))).reverse();
  if (visible.length === 0) return null;
  return (
    <div className="alert-banners" data-testid="alert-banners">
      {visible.map((change) => {
        const key = alertKey(change);
        return (
          <div
            key={key}
            className="alert-banner"
            data-level={LEVEL[change.to]}
            data-testid="alert-banner"
            role="alert"
            aria-live="assertive"
          >
            <span className="alert-banner-icon" aria-hidden="true">
              <StatusIcon status={change.to} />
            </span>
            <div className="alert-banner-body">
              <strong className="alert-banner-headline">{HEADLINE[change.to]}</strong>
              <span className="alert-banner-detail">
                Status changed from <strong>{change.from}</strong> to <strong>{change.to}</strong> at simulated time{" "}
                {formatElapsed(change.t)} ({change.t.toFixed(2)} s), seen at {clockTime(change.at)}. Synthetic,
                non-clinical thresholds -- not a clinical alarm.
              </span>
            </div>
            <button
              type="button"
              className="btn alert-banner-dismiss"
              onClick={() => onDismiss(key)}
              aria-label={`Dismiss alert: status changed to ${change.to}`}
            >
              Dismiss
            </button>
          </div>
        );
      })}
    </div>
  );
}
