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

export default function App() {
  return (
    <main>
      <header>
        <h1>StentGuard</h1>
        <p>Intelligent Monitoring of Coronary Blood Flow -- academic research prototype.</p>
      </header>
      <DisclaimerBanner />
      <StatusOverview />
      <SimulationPanel />
    </main>
  );
}
