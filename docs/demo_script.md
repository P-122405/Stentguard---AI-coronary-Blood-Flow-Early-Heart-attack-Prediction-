# StentGuard — Live Demo Script

A numbered walkthrough for presenting the StentGuard monitoring dashboard
live. Each step gives **(a) Do:** what to click or type, **(b) Screen:**
what appears, and **(c) Say:** one or two sentences to say out loud.

The arc: **Patient A** tracks the healthy reference; **Patient D** is a
clearly failed stent; then the main event, **Patient E**, whose stent
re-narrows while you watch — a *simulated progression (time-compressed,
synthetic)* — until the status changes live and the alert fires.

Every number below comes from the code, the docs it cites, or live runs of
the real backend: Patients A–D on 2026-10-09, and Patient E streamed from
start to finish for 150 s on 2026-10-13 (timeline in Part 4). Patient E's
simulated times are exact; the wall clock matches them 1:1 while nothing is
paused.

Timing (5 minutes): setup 0:00–0:40, Patient A 0:40–1:30, Patient D
1:30–2:20, Patient E 2:20–4:25 (its progression runs 2 minutes, then
Stop), closing 4:25–4:55. That leaves 5 s spare, so keep A and D to their
50 s each; doing Part 1 before the audience arrives frees another 40 s.
Patient E can also be started first and left running while you show A and
D in a second browser tab, if time is short.

---

## Part 1 — Start and seed (before the audience arrives, or 0:00–0:40)

**1. Start the app with one command.**
- **Do:** Double-click `start.bat` in the repository folder (Windows), or run
  `./start.sh` on Linux or macOS. The first run installs the environment,
  builds the dashboard, trains the model if it is missing, seeds the patients
  and starts the backend. Later runs skip the steps that are already done.
- **Setup before the audience arrives (optional, with the app stopped):** run
  `python scripts/seed_demo_patients.py --clean-history` from the repository
  root. It backs up the database to `backups/`, then removes every monitoring
  session, measurement, prediction and event, so the demo starts with an empty
  history. The seven seeded patients and their procedures, vessels, lesions and
  stents are kept. The command prints the row counts before and after.
- **Screen:** The launcher prints one line for each step. Then the browser
  opens `http://127.0.0.1:8000`, which serves the dashboard and the API from
  one port. The seed step lists the patients it created; running it again
  creates no duplicates.
- **Say:** "Seven synthetic patients, all with the same 80% lesion and a
  deployed stent. A to D differ in how well the stent opened the artery.
  Patients E, F and G have stents that re-narrow during monitoring, each at
  its own speed."

**2. Open the dashboard.**
- **Do:** The browser opens by itself. If it does not, open
  `http://127.0.0.1:8000`.
- **Screen:** The disclaimer banner, the status strip (model
  `random_forest_v1`, dataset `0.1.0`), and the **Patients** list with seven
  cards. The model is loaded when the server starts, so the status strip reads
  "model loaded" at once; if it ever reports a load error, it gives the reason. Each card has a status badge — **✓ within healthy range (1.03x)**,
  **! deviating (1.10x)**, **! deviating (1.55x)**, **!! significantly
  deviating (4.85x)**, and for Patient E **✓ within healthy range
  (1.06x)** under a **PROGRESSIVE** tag and the line "Simulated progression
  (time-compressed, synthetic): effectiveness 0.90 to 0.25 over 120 s
  (sigmoid)".
**Say:** "Nothing here is a real patient or a measurement. It is a
  simulation and a classifier trained on synthetic data, and it is not a
  medical device."

## Part 2 — Patient A tracks the healthy reference (0:40–1:30)

**3. Open Patient A.**
- **Do:** Click **Patient A - well-deployed stent**.
- **Screen:** Monitoring starts by itself. The stented vessel on the left,
  the **Healthy reference (simulated)** on the right, at one scale:
  **Min. lumen diameter 3.84 mm (4% narrowing)** against **4.00 mm**. The
  comparison panel: **✓ Within healthy range**, "Pressure drop is 1.03
  times the healthy reference", lumen area 92.2% of healthy. **Trend:
  stable**. ML class **healthy** (0.89) after about 3 s.
- **Do:** Scroll to **Metrics**.
- **Screen:** **Pressure drop across the vessel** and **Velocity at the
  narrowest section** (axes from 0): solid patient and dashed reference
  almost on top of each other. **Deviation from healthy**: a flat line at
  1.03, just under the dotted 1.08 line.
- **Say:** "The reference is the same vessel simulated with no lesion and
  no stent. A well-deployed stent tracks it almost exactly — 3% more
  pressure drop."

## Part 3 — Patient D is a failed stent (1:30–2:20)

**4. Open Patient D.**
- **Do:** Click **All patients**, then **Patient D - failing stent**.
- **Screen:** A marked narrowing: **Min. lumen diameter 1.76 mm (56%
  narrowing)**. **!! Significantly deviating**, "Pressure drop is 4.85
  times the healthy reference"; lumen area 19.4% of healthy; velocity at
  the narrowing 5.17x. ML **moderate** (1.00). **Trend: stable** — this
  stent is bad, but it is not changing. Deviation chart: flat at 4.85, in
  the *significantly deviating* band. **Narrowing over time**: flat at 56%,
  "No simulated progression recorded for this stent".
- **Say:** "That is what a failed stent looks like here: a fifth of the
  healthy lumen, five times the pressure drop. It is a fixed state. Next is
  a patient whose stent fails while we watch."

## Part 4 — Patient E: watching a stent re-narrow (2:20–4:25)

Patient E's stent effectiveness declines from 0.90 to 0.25 over 120 s on a
sigmoid: slowly at first, fastest in the middle, slowly at the end. It
starts **within the healthy range**, so both status changes happen live,
each with its own banner. Times below are **simulated seconds on the
comparison panel's clock** (the clock rounds down, so 24.6 s reads 00:24),
from the 2026-10-13 run.

| Clock | Narrowing | Pressure-drop ratio | Status | ML class | Trend / event |
|---|---|---|---|---|---|
| 00:00 | 8.0% | 1.06 | within healthy range | — (warming up) | stable |
| 00:03 | 8.1% | 1.06 | within healthy range | healthy (0.71) | stable |
| 00:10 | 8.4% | 1.06 | within healthy range | healthy (0.71) | stable |
| 00:20 (20.6 s) | 9.6% | 1.07 | within healthy range | healthy (0.71) | rising; **trend_warning** event: 6 s to 1.08 |
| 00:24 (24.6 s) | 10.3% | 1.08 | **deviating** | healthy (0.71) | **banner 1**, warning event; rising, 1473 s to 3.25 |
| 00:30 | 11.5% | 1.09 | deviating | healthy (0.68) | rising, 1018 s |
| 00:40 (40.2 s) | 15.9% | 1.15 | deviating | **mild** (0.50) | rising, 396 s |
| 00:50 | 23.1% | 1.28 | deviating | mild (0.99) | rising, 154 s |
| 01:00 | 33.8% | 1.63 | deviating | mild (0.99) | rising, 46 s |
| 01:03 (63.8 s) | 38.1% | 1.87 | deviating | mild (1.00) | **trend_warning** event: 28 s to 3.25 |
| 01:10 | 43.8% | 2.36 | deviating | mild (0.80) | rising, 12 s |
| 01:17 (77.0 s) | 49.8% | 3.21 | deviating | **moderate** (0.72) | rising |
| 01:17 (77.4 s) | 50.3% | 3.32 | **significantly deviating** | moderate | **banner 2**, critical event |
| 01:20 | 51.9% | 3.64 | significantly deviating | moderate (0.92) | rising (top band, no estimate) |
| 01:30 | 56.2% | 4.91 | significantly deviating | moderate (1.00) | rising |
| 01:40 | 58.5% | 5.91 | significantly deviating | moderate (1.00) | rising |
| 02:00 (120.6 s) | 60.0% | 6.71 | significantly deviating | moderate (1.00) | final value reached, holding |
| 02:09 (129.8 s) | 60.0% | 6.71 | significantly deviating | moderate (1.00) | stable |
| 02:30 | 60.0% | 6.71 | significantly deviating | moderate (1.00) | stable |

**5. Open Patient E and set the scene (clock 00:00–00:20).**
- **Do:** Click **All patients**, then **Patient E - progressive
  restenosis**.
- **Screen:** **✓ Within healthy range**, ratio 1.06, narrowing 8%. Under
  the live readings: "Simulated progression (time-compressed, synthetic):
  narrowing 8.0% and tightening". The comparison panel shows **Trend:
  stable** and the progression row "stent effectiveness 0.900, narrowing
  8.0%".
- **Say (by 00:20):** "Patient E starts as a good stent: 8% of the lesion
  left, inside the healthy range. Over the next two minutes its stent
  effectiveness is scheduled to fall from 0.90 to 0.25 — a time-compressed,
  synthetic stand-in for in-stent restenosis, not a model of how fast it
  really happens."

**6. The first status change (clock 00:20–00:24).**
- **Screen:** At **00:20** the trend turns **rising** and the **Events**
  list (newest first) gains a **trend_warning**: 6 s to the 1.08
  threshold. At **00:24** (24.6 s) the ratio passes 1.08 at 10.3%
  narrowing. A banner
  appears at the top of the monitor — single border, **!** — "Now deviating
  from the healthy reference: status changed from within healthy range to
  deviating at simulated time 00:24 (24.6 s)". The badge turns **!
  Deviating**; the deviation chart gets a vertical line labelled
  "-> deviating (25 s)"; the Events list gains a warning
  **comparison_status_changed**.
- **Say (at ~00:24):** "First change: the pressure drop is now 8% above
  the reference, and the status has moved from within range to deviating."
- **Do:** Click **Dismiss** on the banner.

**7. The ML class moves (clock 00:40).**
- **Screen:** At **00:40** the ML classifier changes from **healthy** to
  **mild**, at 15.9% narrowing.
- **Say (at ~00:40):** "The classifier has just moved to mild. Its training
  labels put that boundary at 10%; it is a few points late, which is the
  known healthy/mild weakness of this model."

**8. The climb and the second trend warning (clock 00:50–01:03).**
- **Do:** Scroll so **Deviation from healthy** and **Narrowing over time**
  are both visible.
- **Screen:** Both charts show the whole session from 00:00: narrowing
  bending upward past 20% then 30%, the ratio curving up through the
  *deviating* band towards the dotted **3.25** line. The patient vessel's
  narrowing visibly tightens. At **01:03** the trend row reads "next
  threshold 3.25 in about 28 s (linear estimate)" and the Events list gains
  a second **trend_warning**.
- **Say (at ~01:00):** "A third of the lesion is back and the pressure drop
  is 1.6 times the reference." **(at ~01:03):** "A trend warning: on a
  straight line, the next threshold is under 30 seconds away. The curve is
  still steepening, so the real crossing comes sooner."

**9. The second status change (clock 01:17).**
- **Screen:** At **01:17** (77.0 s) the ML class moves to **moderate** at
  49.8%; at 77.4 s the ratio passes 3.25 at 50.3% narrowing. A second
  banner appears — double border, **!!** — "Now significantly deviating
  from the healthy reference: status changed from deviating to
  significantly deviating at simulated time 01:17 (77.4 s)". The badge
  turns **!! Significantly deviating**; the deviation chart gets a second
  vertical line, "-> significantly deviating (77 s)"; the Events list gains
  a critical **comparison_status_changed**.
- **Say (at ~01:17):** "There it is: half the lesion is back, the pressure
  drop is past three and a quarter times the reference, and the status has
  changed a second time while we watched. The trend warning came 14
  seconds before it."
- **Do:** Click **Dismiss** on the banner.

**10. Holding at the end (clock 01:20–02:00).**
- **Screen:** The ratio keeps climbing in the top band (no estimate: there
  is no higher threshold): 3.64 at 01:20, 4.91 at 01:30, 5.91 at 01:40. At
  **02:00** (120.6 s) the progression row reads "final value reached,
  holding" at 60% narrowing, ratio 6.71. (If you wait, the trend turns
  **stable** at 02:09.)
- **Say (at ~02:00):** "The schedule has finished: 60% narrowing, a
  pressure drop nearly seven times the reference. Monitoring would carry on
  at that state until we stop it."

**11. Stop (clock ~02:05).**
- **Do:** Click **Stop**.
- **Screen:** Status `stopped`; the monitoring session shows an end time.
- **Say:** "Stopping — or closing the page — ends the stream and the
  recorded session."

## Optional — the ward (about one minute, before the closing)

**W1. Open the ward.**
- **Do:** Click **Ward** in the header.
- **Screen:** Seven patient tiles, the disclaimer "Simulated ward", and an empty alarm bar.
- **Say:** "This is every stented patient at once, in one simulated ward. It is not a clinical alarm system."

**W2. Start it and watch the alarms.**
- **Do:** Click **Start ward**, then **Enable alarm sound**.
- **Screen:** Patients B and C raise warnings and Patient D a critical alarm, all at start. The tiles reorder with Patient D first.
- **Say:** "A warning chimes once. The critical alarm repeats until someone acknowledges it."

**W3. Acknowledge and attach.**
- **Do:** Click **Acknowledge** on Patient D's alarm, then click Patient D's tile.
- **Screen:** The sound stops and the alarm stays, marked acknowledged. The analysis opens with the note that the ward owns the session; Stop and Pause are disabled.
- **Say:** "Acknowledging stops the sound, not the alarm. This view joins the ward's own session, so leaving it does not stop the ward."

**Timeline of the reference ward run** (times from ward start, from `docs/report/measurements/ward_reference_300s.json`, the 300 s run of 16 October 2026 with the acknowledgement at about 60 s; Table 8.7 of the report):
- 0.4 s: Patient D critical ("Significantly deviating at ward start"); Patients B and C warnings ("Deviating at ward start").
- 9.0 s: Patient G warning, from within the healthy range to deviating.
- 24.8 s: Patient E warning.
- 46.4 s: Patient F warning (its stent declines slowly, so it alarms later than G and E, but well before 300 s).
- 57.6 s: Patient G escalates to critical (warning cleared as "escalated").
- 61.4 s: the presenter acknowledges Patient D's critical alarm. Its sound stops; the alarm stays.
- 77.6 s: Patient E escalates to critical.
- 300 s: the ward stops. Patient F is still a warning at the end: it never reached significantly deviating in that time.

**W4. Stop the ward.**
- **Do:** Click **All patients**, then **Ward**, then **Stop ward**.
- **Say:** "The ward stops every patient's session together."

---

## Part 5 — Closing (4:25–4:55)

**12. Summarise what it is and is not.**
- **Do:** Scroll back to the top.
- **Screen:** The disclaimer banner.
- **Say:** "StentGuard is an end-to-end research prototype: a 0D,
  physics-inspired blood-flow model, a synthetic dataset and classifier,
  and a continuous patient-versus-healthy-reference monitor that can play a
  prescribed, time-compressed progression. It is not CFD, it does not
  simulate stent mechanics or biology, the patients are synthetic, and it
  is not a medical device."

---

## Likely questions

**Q1. Why Random Forest rather than the other two models?**
All three candidates had their hyperparameters fixed in advance and were
trained on the train split and scored on the validation split only.
Random Forest had the best validation macro-F1: 0.860, against 0.854 for
Gradient Boosting and 0.573 for Logistic Regression. Macro-F1 was the
pre-declared selection metric, so the choice was mechanical, not a
judgement call (`docs/ml_methodology.md` §5–6).

**Q2. Why a 0D (lumped, algebraic) model instead of CFD?**
The project's question is whether a classifier can recognise flow states
from pressure and flow signals, not to resolve a 3D flow field. A
Hagen–Poiseuille-style resistance model keeps the chain from stenosis to
effective radius to resistance to pressure drop explicit, testable and
fast enough to generate 280 runs and stream live. The cost is stated
plainly: no spatial field, no turbulence, a rigid wall, a single-harmonic
waveform, and a fixed outlet pressure (`docs/mathematical_model.md` §1,
§4–5).

**Q3. How was data leakage prevented?**
In two ways. First, ground-truth columns such as `stenosis_percentage`,
the effective radius and area, the total resistance, and the stent fields
are kept as metadata only. `check_leakage_columns` raises an error if any
of them reaches the feature matrix. Second, the split unit is the case,
not the row, so overlapping windows from one run, or a pre/post-stent
pair, can never land in both train and test (`docs/ml_methodology.md` §2,
§4).

**Q4. Why was the test set evaluated only once?**
If test scores influenced model choice, the test number would become a
second validation score and overstate performance. The winner was fixed
on validation alone, refit on train plus validation, and scored on test
exactly once: accuracy 0.9225 and macro-F1 0.9242 on 387 rows. The
trade-off is a single test number with no variance estimate
(`docs/limitations.md`, validation section).

**Q5. What does the confidence number mean?**
It is the Random Forest's `predict_proba` value for the predicted class:
the average over the 300 trees of each tree's probability for that class
(`backend/app/services/inference.py`). It measures how strongly the
forest agrees on synthetic data. It is not a clinical probability, and it
is not a calibrated risk. For example, about 68% for the 0.85-effectiveness
patient means the forest is split near the healthy/mild boundary.

**Q6. Why does the 0.85-effectiveness patient come out as "healthy" when
its label is mild?**
The residual is 80% × (1 − 0.85) = 12%, just above the 10% healthy/mild
cut-off. All of the test-set error (30 of 387 rows) is healthy/mild
confusion, so this boundary case is the model's known weakness, not a
new bug (`docs/limitations.md`, ML section).

**Q7. How is the stent modelled?**
As a single parameter substitution: residual = pre-stent stenosis × (1 −
effectiveness), which is then run through exactly the same simulator.
There is no strut geometry, deployment mechanics or tissue response
(`docs/mathematical_model.md` §3, §5).

**Q8. Why does Logistic Regression do so badly?**
Its validation macro-F1 is 0.573, against about 0.86 for both tree
ensembles. That suggests the relationship between features and classes is
not linear in this feature space. Resistance scales with 1/r⁴, for one
thing. Leakage is checked separately and mechanically, so the gap is not
a sign of a labelling error (`docs/limitations.md`, ML section).

**Q9. Is the result reproducible?**
The committed experiment record was produced on Python 3.12.3 (model hash
`24f73474…`), while `requirements-lock.txt` pins the Python 3.11.9
environment used for development and this demo (model hash `6dc2c742…`).
Both give identical validation and test metrics; only the serialized
model's hash and timestamps differ (`docs/ml_methodology.md` §9).

**Q10. Would this work on real patients?**
That has not been established. Every training row, and every evaluation
label, comes from the same synthetic simulator, so all reported metrics
measure agreement with that simulator, never with real outcomes
(`docs/limitations.md`).

**Q11. How is the healthy reference computed?**
When monitoring starts, the backend takes the patient's own simulation
configuration — same vessel radius and length, same heart rate, inlet flow
and duration — sets the stenosis to 0% and removes the stent, and runs it
through exactly the same simulator call (`healthy_reference.py` →
`_run_scenario` → `simulate()`). Both runs share one time grid, so every
frame pairs the patient and the reference at the same instant, and the
comparison block is simple arithmetic on the two. It is a simulated
comparator, never a real patient or a population norm.

**Q12. Why does continuous streaming repeat cardiac cycles?**
The simulator computes a whole trajectory in one algebraic pass; there is
no solver to keep stepping. Every value in it is a function of the
periodic flow waveform, so after Phase 3's two warm-up beats the
trajectory is an exact steady state. The backend therefore repeats the
largest whole number of cycles the 10 s run contains (ten beats, 1.6–9.6 s)
with `t` counting up monotonically. Because the loop is a whole number of
periods, the beat after the seam is exactly the beat that would follow, so
there is no jump; a 120 s test run confirmed it. The trade-off, stated in
`docs/limitations.md`: nothing evolves over time — a long session shows the
same beat repeated.

**Q13. Why are the absolute pressure curves almost identical?**
Because in this model the inlet pressure is the fixed outlet pressure plus
the pressure drop: `P_inlet(t) = P_ref + ΔP_total(t)`, with `P_ref` the same
fixed 60 mmHg reference pressure for patient and healthy reference
(`docs/mathematical_model.md` §3, "the downstream circulation is collapsed
into one fixed reference pressure", §4). The drop itself is
`ΔP_total(t) = Q(t) · R_total`, and `Q(t)` is the same imposed waveform for
both runs. With the default vessel the healthy drop peaks at about
0.47 mmHg, and even the failing stent (56% residual) only raises it to about
2.27 mmHg, so the two inlet curves differ by at most 1.8 mmHg on top of
60 mmHg -- about 3%. The narrowing changes the *drop* (and `R_extra`, which
scales with `1/r_eff⁴` over the 6 mm lesion only), not the 60 mmHg baseline
both curves sit on. That is why the dashboard leads with the pressure drop,
the velocity at the narrowing (`v = Q / A(r_eff)`) and their ratio to the
reference, and keeps absolute pressure below them with a marked axis break.


**Q14. How is the progression modelled?**
As a prescribed schedule, not as biology. The stent's recorded
effectiveness declines from its starting value to a final value over a set
number of seconds (linear or sigmoid). At session start the backend
precomputes one step per heartbeat: each step is an ordinary run of the
same simulator with that beat's effectiveness, through the same
`simulate_after_stent()` path as every other session, and no step changes
the residual narrowing by more than 1 percentage point. Patient E's 120 s
plan is 152 steps and takes 0.27 to 0.33 s (six repeated builds, 2026-10-13). The time scale is arbitrary and
compressed; nothing about it says how fast real restenosis happens
(`docs/limitations.md`).

**Q15. Why do the steps switch at heartbeat boundaries?**
So the change never shows as a glitch. Each step is a steady periodic
trajectory, so switching mid-beat would splice two different waveforms at
an arbitrary point. Switching at a beat boundary keeps the waveform's
shape; the boundary is taken at the flow minimum, where flow is lowest and
momentarily flat, and pressure drop and velocity at the narrowing are both
proportional to flow. The jump a switch adds is therefore small: across the
whole of Patient E's progression at 25 frames per second, the largest jump
at a switch is about 15% of the largest frame-to-frame jump inside one
heartbeat (pressure 0.041 vs 0.276 mmHg; velocity at the narrowing 0.019
vs 0.123 m/s; measured on 2026-10-13 by docs/report/measurements/switch_jump.py). A test asserts it never exceeds the in-beat jump.

**Q16. What does the trend estimate mean, and what does it not mean?**
It is the slope of the pressure-drop ratio over the last 10 simulated
seconds, and, when the ratio is rising and below the top threshold, the
time a straight line at that slope would take to reach the next threshold.
It is arithmetic on the last 10 seconds, nothing more: it knows nothing
about the schedule, it is not a prediction, and it has no validated
predictive value. On Patient E it said 28 s at 01:03 and the crossing came
14 s later, because the sigmoid was still steepening. The trend_warning
event fires the first time the estimate drops below 30 s, at most once per
threshold per session.
