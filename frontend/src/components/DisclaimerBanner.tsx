/**
 * Phase 6 Step 7: dedicated non-clinical disclaimer (Section 6:
 * "This disclaimer is structural, not incidental -- it must appear in
 * the UI..."; Section 38: "Every UI surface... carrying a prediction
 * includes the non-diagnostic disclaimer"). Always rendered,
 * independent of simulation/prediction state -- a static,
 * presentational component with no props and no API knowledge.
 */
export function DisclaimerBanner() {
  return (
    <aside aria-label="Non-clinical disclaimer" data-testid="disclaimer-banner">
      <p>
        StentGuard is an educational and research simulation prototype. Not a medical device: it is not FDA/CE
        cleared, and it is not intended to diagnose, treat, cure, or prevent any disease. It must never be used,
        presented, or relied upon as a substitute for a qualified clinician&apos;s judgment. All pressure, flow,
        velocity, and ML prediction values shown are outputs of a simplified, reduced-order simulation and a
        classifier trained only on synthetic data -- never measurements from, or a diagnosis of, a real patient.
      </p>
    </aside>
  );
}
