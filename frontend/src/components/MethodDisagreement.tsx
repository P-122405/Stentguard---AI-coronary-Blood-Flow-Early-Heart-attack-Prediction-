/**
 * The neutral note shown when the physics status and the ML class disagree. The backend decides
 * agreement (`ComparisonFrame.ml_agrees_with_status`); this file only words it. Shared by the
 * comparison panel and the patient detail header, so the wording and the link stay in one place.
 */
import type { ComparisonFrame, ComparisonStatus } from "../api/types";

export const LIMITATION_ANCHOR_ID = "limitation-class-boundary";

const ML_LEVEL: Record<string, number> = { healthy: 0, mild: 1, moderate: 2, severe: 2 };
const STATUS_LEVEL: Record<ComparisonStatus, number> = {
  "within healthy range": 0,
  deviating: 1,
  "significantly deviating": 2,
};

/** Which class boundary a physics/ML disagreement sits at, for the neutral note. */
export function disagreementBoundary(status: ComparisonStatus, mlClass: string | null): string {
  const levels = [STATUS_LEVEL[status], mlClass !== null ? (ML_LEVEL[mlClass] ?? -1) : -1].sort();
  if (levels[0] === 0 && levels[1] === 1) return "near the healthy/mild boundary";
  if (levels[0] === 1 && levels[1] === 2) return "near the mild/moderate boundary";
  return "when a value lies close to a class boundary";
}

/**
 * Renders nothing unless the backend says the two methods disagree. The link to the known-limitation
 * note exists only on the comparison panel, so other screens pass `showLimitationLink={false}`.
 */
export function MethodDisagreementNote({
  comparison,
  showLimitationLink = true,
}: {
  comparison: ComparisonFrame;
  showLimitationLink?: boolean;
}) {
  if (comparison.ml_agrees_with_status !== false) return null;
  return (
    <p className="method-disagreement" role="note" data-testid="method-disagreement">
      The two methods disagree: the physics comparison says <strong>{comparison.status}</strong>, the ML classifier says{" "}
      <strong>{comparison.ml_flow_state}</strong>. This happens {disagreementBoundary(comparison.status, comparison.ml_flow_state)},
      where the threshold and the classifier can fall on different sides. Both results are shown.
      {showLimitationLink && (
        <>
          {" "}
          <a href={`#${LIMITATION_ANCHOR_ID}`}>See the known limitation.</a>
        </>
      )}
    </p>
  );
}
