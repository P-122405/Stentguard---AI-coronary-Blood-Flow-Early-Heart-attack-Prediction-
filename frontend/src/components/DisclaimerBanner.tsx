/**
 * Phase 6 Step 7: dedicated non-clinical disclaimer (Section 6:
 * "This disclaimer is structural, not incidental -- it must appear in
 * the UI..."; Section 38: "Every UI surface... carrying a prediction
 * includes the non-diagnostic disclaimer"). Always rendered,
 * independent of simulation/prediction state -- a static,
 * presentational component with no props and no API knowledge.
 *
 * Part C1: shown as a thin bar with the short statement on one line. The
 * full notice is one click away in a disclosure, and stays in the DOM so it
 * can be read by assistive technology and searched.
 */
function WarningIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M12 3.5 22 20.5H2L12 3.5Z"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path d="M12 9.5v5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <circle cx="12" cy="17.2" r="1" fill="currentColor" />
    </svg>
  );
}

export function DisclaimerBanner() {
  return (
    <aside aria-label="Non-clinical disclaimer" data-testid="disclaimer-banner" className="disclaimer-banner">
      <span className="disclaimer-icon">
        <WarningIcon />
      </span>
      <p className="disclaimer-summary">
        <strong>Not a medical device.</strong> Research simulation on synthetic data only. Not for diagnosis or treatment.
      </p>
      <details className="disclaimer-details">
        <summary>Full notice</summary>
        <p>
          StentGuard is an educational and research simulation prototype. It is not FDA/CE cleared, and it is not
          intended to diagnose, treat, cure, or prevent any disease. It must never be used, presented, or relied upon as
          a substitute for a qualified clinician&apos;s judgment. All pressure, flow, velocity, and ML prediction values
          shown are outputs of a simplified, reduced-order simulation and a classifier trained only on synthetic data --
          never measurements from, or a diagnosis of, a real patient.
        </p>
      </details>
    </aside>
  );
}
