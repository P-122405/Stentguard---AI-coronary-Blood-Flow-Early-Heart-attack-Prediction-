// StentGuard -- Phase 6 application shell.
// Proves Browser -> API client -> FastAPI -> Phase 5 services works
// end-to-end (Section 11 of the Step 2 brief). Live vessel
// visualization (Step 5), metrics/charts (Step 6), and the ML
// prediction panel (Step 7) are all nested inside `SimulationPanel`,
// which owns the single `useSimulation()` session state they all
// read from -- see that component's own module docstring.
//
// Step 7 replaces the inline one-line disclaimer text with the
// dedicated `DisclaimerBanner` (Section 6: "must appear in the UI...
// structural, not incidental"), kept at the top level so it stays
// visible regardless of simulation/prediction state.
import { DisclaimerBanner } from "./components/DisclaimerBanner";
import { SimulationPanel } from "./components/SimulationPanel";
import { StatusOverview } from "./components/StatusOverview";
import { ThemeToggle } from "./components/ThemeToggle";

function PulseMark() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
      <path
        d="M2 12h4l2 7 4-14 2 7h8"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export default function App() {
  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="brand">
          <div className="brand-mark">
            <PulseMark />
          </div>
          <div className="brand-text">
            <h1>StentGuard</h1>
            <p>Intelligent Monitoring of Coronary Blood Flow -- academic research prototype.</p>
            <span className="research-tag">Research prototype</span>
          </div>
        </div>
        <ThemeToggle />
      </header>

      <main id="main" className="app-main">
        <DisclaimerBanner />
        <SimulationPanel />
        <StatusOverview />
      </main>
    </div>
  );
}
