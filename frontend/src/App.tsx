// StentGuard -- application shell.
// Three views share the header: the Patients view (single-patient analysis, see `SimulationPanel`),
// the Ward view (every stented patient at once, with alarms, see `WardView`), and the patient detail
// view (one ward patient, opened from a ward card, see `PatientDetail`). All three stay mounted and
// only one is shown, so the ward's summary stream stays connected while a user looks at a single
// patient, and going Back to the ward keeps the ward's state.
//
// The ward stream is opened once here and passed down, so the ward view and the detail view share
// it. The critical banner is pinned above the detail view too, so alarms for other patients are not
// missed while a single patient is open.
//
// Step 7 replaces the inline one-line disclaimer text with the dedicated `DisclaimerBanner`
// (Section 6: "must appear in the UI... structural, not incidental"). It sits at the top of
// the patient view; the ward view has its own disclaimer (simulated, not a clinical alarm system).
import { useEffect, useState } from "react";

import { criticalStack } from "./alarms/alarmRules";
import { DisclaimerBanner } from "./components/DisclaimerBanner";
import { SimulationPanel } from "./components/SimulationPanel";
import { StatusOverview } from "./components/StatusOverview";
import { ThemeToggle } from "./components/ThemeToggle";
import { CriticalBanner } from "./components/ward/CriticalBanner";
import { WardView, type WardAttachRequest } from "./components/ward/WardView";
import { PatientDetail } from "./detail/PatientDetail";
import { useWardActions } from "./hooks/useWardActions";
import { useWardStream } from "./hooks/useWardStream";

type AppView = "patients" | "ward" | "detail";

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
  const [wardAlarmCount, setWardAlarmCount] = useState(0);
  const [detailTarget, setDetailTarget] = useState<WardAttachRequest | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const ward = useWardStream();
  const actions = useWardActions();

  // The clock drives the elapsed times in the banner and the detail view.
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, []);

  const wardPatients = ward.snapshot?.patients ?? [];
  const wardAlarms = ward.snapshot?.alarms ?? [];
  const detailPatient = detailTarget ? (wardPatients.find((p) => p.patient_id === detailTarget.patientId) ?? null) : null;

  function openWardPatient(request: WardAttachRequest) {
    setDetailTarget(request);
    setView("detail");
    // Start at the top, so the patient's header is not hidden under the pinned critical banner.
    window.scrollTo(0, 0);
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
              aria-pressed={view === "ward" || view === "detail"}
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
          <SimulationPanel />
          <StatusOverview />
        </div>
        <div className="app-view" hidden={view !== "ward"}>
          <WardView onOpenPatient={openWardPatient} onUnacknowledgedChange={setWardAlarmCount} stream={ward} />
        </div>
        <div className="app-view dark-monitor" hidden={view !== "detail"}>
          <CriticalBanner
            alarms={criticalStack(wardAlarms, wardPatients)}
            patients={wardPatients}
            now={now}
            onAcknowledge={actions.acknowledge}
            onNotifyDoctor={actions.notifyDoctor}
            pendingId={actions.pendingId}
          />
          <PatientDetail
            patient={detailPatient}
            thresholds={ward.snapshot?.thresholds ?? null}
            alarms={wardAlarms}
            log={ward.snapshot?.log ?? []}
            actions={actions}
            onBack={() => setView("ward")}
            now={now}
          />
        </div>
      </main>
    </div>
  );
}
