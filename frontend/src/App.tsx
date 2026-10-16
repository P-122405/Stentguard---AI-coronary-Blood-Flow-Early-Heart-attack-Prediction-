// StentGuard -- application shell.
// Two views share the header: the Patients view (single-patient analysis, see
// `SimulationPanel`) and the Ward view (every stented patient at once, with alarms, see
// `WardView`). Both stay mounted and only one is shown, so the ward's summary stream stays
// connected while a user looks at a single patient, and opening a ward tile attaches to the
// session the ward already runs instead of starting a second one.
//
// Step 7 replaces the inline one-line disclaimer text with the dedicated `DisclaimerBanner`
// (Section 6: "must appear in the UI... structural, not incidental"). It sits at the top of
// the patient view; the ward view has its own disclaimer (simulated, not a clinical alarm system).
import { useState } from "react";

import { DisclaimerBanner } from "./components/DisclaimerBanner";
import { SimulationPanel } from "./components/SimulationPanel";
import { StatusOverview } from "./components/StatusOverview";
import { ThemeToggle } from "./components/ThemeToggle";
import { WardView, type WardAttachRequest } from "./components/ward/WardView";

type AppView = "patients" | "ward";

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
  const [view, setView] = useState<AppView>("patients");
  const [attach, setAttach] = useState<WardAttachRequest | null>(null);
  const [wardAlarmCount, setWardAlarmCount] = useState(0);

  function openWardPatient(request: WardAttachRequest) {
    setAttach(request);
    setView("patients");
  }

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
        <div className="header-controls">
          <nav className="view-switch" aria-label="Views">
            <button
              type="button"
              className="btn"
              aria-pressed={view === "patients"}
              onClick={() => setView("patients")}
              data-testid="nav-patients"
            >
              Patients
            </button>
            <button
              type="button"
              className="btn"
              aria-pressed={view === "ward"}
              onClick={() => setView("ward")}
              data-testid="nav-ward"
            >
              Ward
              {wardAlarmCount > 0 && (
                <>
                  <span className="ward-badge" aria-hidden="true" data-testid="nav-ward-alarm-count">
                    {wardAlarmCount}
                  </span>
                  <span className="visually-hidden">, {wardAlarmCount} unacknowledged alarms</span>
                </>
              )}
            </button>
          </nav>
          <ThemeToggle />
        </div>
      </header>

      <main id="main" className="app-main">
        <div className="app-view" hidden={view !== "patients"}>
          <DisclaimerBanner />
          <SimulationPanel attachRequest={attach} onAttachHandled={() => setAttach(null)} />
          <StatusOverview />
        </div>
        <div className="app-view" hidden={view !== "ward"}>
          <WardView onOpenPatient={openWardPatient} onUnacknowledgedChange={setWardAlarmCount} />
        </div>
      </main>
    </div>
  );
}
