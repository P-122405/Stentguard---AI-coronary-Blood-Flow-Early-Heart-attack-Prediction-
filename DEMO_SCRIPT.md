# StentGuard: a 3-minute demo

Before you start: run `start.bat` and wait for the dashboard at http://localhost:5173. Then open the **Ward** tab. Everything below is simulated. Say so at the start: "Synthetic patients, simulated alarms, not a clinical system."

## 0:00 to 0:30: the ward and the insights strip

1. Click **Ward**.
   > "Seven stented patients, monitored at once. Each card compares that patient's vessel with a healthy reference of the same vessel."
2. Point at the header, then the **critical banner** and the **warning bar**.
   > "Warnings are amber, criticals are red. The critical banner is pinned to the top, so a critical alarm is never buried."
3. Point at the **insights strip** above the grid: the status counts, the longest-waiting critical, and the fastest-rising patient.
   > "The strip answers three questions at a glance: how many are critical, who has waited longest, and who is getting worse fastest."

## 0:30 to 1:00: Patient D goes critical, with sound

4. Click **Start ward** if it is not running yet. This also unlocks the alarm sound in the browser. If the **Sound off** button is showing, click it.
   > "Browsers only allow sound after a click, so starting the ward is the first click."
5. Point at **Patient D - failing stent**: Critical, about +385%.
   > "Patient D's stent is failing. The pressure drop across it is almost five times the healthy value. The alarm repeats until someone acknowledges it."
6. Pause a moment for the tone. Then use **Mute sound** once, and unmute.
   > "Mute silences the sound, but the alarm stays on screen."

## 1:00 to 1:30: Notify the doctor, then acknowledge

7. On the critical banner, click **Notify doctor** for Patient D.
   > "This logs a timestamped notification to the alarm record. Nothing is sent to a real person. That is a deliberate limit of this demo."
8. Click **Acknowledge**.
   > "Acknowledging stops the tone for this alarm. The red row stays while the condition lasts, and clears only when the vessel returns to normal."

## 1:30 to 2:10: Patient D's detail view

9. Click the **Patient D** card to open its detail view.
   > "The solid line is this patient. The dashed line is the healthy reference of the same vessel, on the same axes. The red shading is where the patient is significantly deviating."
10. Hover over the chart, then hover a triangle on the top edge.
    > "Each triangle is a logged alarm. Hover one to read the alarm record: its level, cause and time."
11. Click **1 min**, then **All**.
    > "The time window changes what we see. All covers the last 30 minutes, with full detail for the newest five and one point a second before that."
12. Click **Pressure drop** in the metric tabs.
    > "Pressure, flow and velocity are plotted per cardiac cycle, with a band for the lowest and highest value in each cycle. The pulse shows, without the noise of raw sampling."
13. Point at the KPI cards.
    > "The current value, the healthy baseline, the deviation, the trend over thirty seconds, how long the patient has been critical, and how long since the last alarm."

## 2:10 to 2:35: Patient B, and the ML and physics disagreement

14. Click **Back to ward**, then open **Patient B**.
    > "Patient B's physics status is warning. The machine-learning classifier calls it healthy."
15. Point at the amber note: "The two methods disagree".
    *If the note is not showing on this run, say so and point at the ML badge on the header instead: the classifier's call can change between runs.*
    > "The classifier is trained on the same simulated data, and it can disagree with the physics near a class boundary. We show both, and say so, instead of hiding one."

## 2:35 to 3:00: the insights panel

16. Scroll to the **Insights** panel on Patient B or Patient D.
    > "Time in each status as a bar, the alarm counts, the peak deviation, how often the ML and the physics agreed, and up to three plain-English lines. Only the lines that are true are shown, most urgent first. No language model writes these. They are fixed rules, each with a test."

## 30-second "how it works"

StentGuard simulates each stented vessel with a reduced-order blood-flow model and runs a healthy reference of the same vessel beside it. The backend streams the pressure, flow and velocity, and the comparison, about 25 times a second. A ward alarm engine raises, escalates and clears warnings and criticals from the thresholds in one config file, and holds an improvement before it clears an alarm. The frontend shows the ward, the alarms, and a detail view with a live chart, KPIs and rule-based insights. A small Random Forest, trained on the same simulated data, gives a severity class beside the physics, and we flag it when they disagree.

## Likely judge questions

**Why synthetic data?**
There is no patient data in this project, and no access to any. A simulated vessel lets us test every state, including failure, recovery and disagreement, on demand and repeatably. The honest claim is about the software, not about patients.

**How were the thresholds chosen?**
They are not clinical. The warning at +8% corresponds to about 10% narrowing, and the critical at +225% to about 50%, in the simulator's own severity bins. They live in one config file, so they can be changed in one place. A real deployment would need them set by clinicians against measured data.

**What would real-world deployment need?**
Measured data from patients or a validated, regulated model; clinical validation of the thresholds and the classifier; a real notification path (paging or the EHR, not a log entry); integration with monitoring hardware; security, audit and access control; and a regulatory route. None of that is in this demo, and the README says so.
