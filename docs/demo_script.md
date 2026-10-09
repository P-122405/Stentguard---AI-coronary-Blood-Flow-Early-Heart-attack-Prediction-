# StentGuard — 5-Minute Live Demo Script

A numbered walkthrough for presenting the StentGuard monitoring dashboard
live. Each step gives **(a) Do:** what to click or type, **(b) Screen:**
what appears, and **(c) Say:** one or two sentences to say out loud.

The dashboard is a continuous monitor for stented patients, compared live
with a healthy reference of the same vessel. Every number below comes from
the code, the docs it cites, or a live run of the real backend with the
seeded Patients A-D on 2026-10-09 (each patient streamed for ~10 s; one
streamed past 120 s).

Rough timing: setup 0:00–0:40, well-deployed patient 0:40–1:40, gap and
status change 1:40–3:00, continuous run past 60 s 3:00–4:20, closing
4:20–5:00.

---

## Part 1 — Start and seed (before the audience arrives, or 0:00–0:40)

**1. Start the backend and seed Patients A-D.**
- **Do:** At the repository root, with the virtual environment active:
  ```bash
  python scripts/seed_demo_patients.py
  uvicorn backend.app.main:app --reload
  ```
- **Screen:** The seed script lists four created patients (or says they
  already exist; running it twice creates no duplicates). Uvicorn serves on
  `http://127.0.0.1:8000`.
- **Say:** "These are four synthetic patients, all with the same 80% lesion
  and a deployed stent. The only difference is how well the stent opened
  the artery."

**2. Start the frontend.**
- **Do:** In a second terminal: `cd frontend` then `npm run dev`, and open
  `http://localhost:5173`.
- **Screen:** The dashboard: the disclaimer banner, the status strip
  (model `random_forest_v1`, dataset `0.1.0`), and the **Patients** list
  with four rows.
- **Say:** "Nothing on this page is a real patient or a measurement. It is
  a simulation and a classifier trained on synthetic data, and it is not a
  medical device."

## Part 2 — A well-deployed stent tracks the healthy reference (0:40–1:40)

**3. Read the patient list.**
- **Do:** Point to the four rows.
- **Screen:** Each row shows the vessel (`LAD segment 1`), **Lesion before
  stent** `80%`, effectiveness (0.95, 0.85, 0.60, 0.30), **Narrowing after
  stent** (4%, 12%, 32%, 56%), the stent model and deployment state
  `deployed`.
- **Say:** "The patient is the entry point. Clicking one opens their
  analysis and starts monitoring. A patient with no vessel or no deployed
  stent can't be monitored, and the analysis view says why."

**4. Monitor the well-deployed patient.**
- **Do:** Click the **Patient A - well-deployed stent** card.
- **Screen:** The analysis view opens and starts by itself: the stented
  patient on the left and the **Healthy reference (simulated)** on the
  right, each with live readings above its vessel, both vessels at the same
  scale; with 0.95 effectiveness only a
  4% narrowing remains, so the two look almost identical. On the pressure
  and flow charts the solid patient line and the dashed reference line lie
  on top of each other. The **Comparison** panel shows **✓ within healthy
  range**, pressure-drop ratio **1.03x**, and, after about 3.2 s, ML class
  **healthy** (confidence 0.89 in the 2026-10-09 run).
- **Say:** "The reference is the same vessel simulated with no lesion and no
  stent, through the same simulator. A well-deployed stent tracks it almost
  exactly — the pressure drop is only 3% higher."

## Part 3 — The gap and the status change (1:40–3:00)

**5. Switch to the under-expanded stent.**
- **Do:** Click **All patients** (this stops Patient A), then the
  **Patient C - under-expanded stent** card.
- **Screen:** A clearly narrower patient vessel beside the unchanged
  reference. The dashed reference line now sits below the solid patient
  pressure line. **Comparison**: **! deviating**, ratio **1.55x**; ML class
  **mild** (0.98). The **Events** list gains a `comparison_status_changed`
  (warning) entry.
- **Say:** "Effectiveness 0.60 leaves 32% of the lesion. The pressure drop
  across the vessel is now 55% higher than the healthy reference, and the
  status changes level."

**6. Switch to the failing stent.**
- **Do:** Click **All patients**, then the **Patient D - failing stent**
  card.
- **Screen:** A marked narrowing. **Comparison**: **!! significantly
  deviating**, ratio **4.85x**, pressure difference up to about +1.8 mmHg
  at peak flow; ML class **moderate** (1.00). A
  `comparison_status_changed` event with severity `critical`. Further down,
  the **Velocity through the narrowing** chart shows the patient at about
  0.83 m/s mean against 0.16 m/s for the reference, and the session-metrics
  table lists patient, healthy reference and difference: mean pressure drop
  +385%, total resistance +385%, flow rate "same".
- **Say:** "At 0.30 effectiveness, 56% of the lesion remains and the
  pressure drop is almost five times the reference. Flow difference stays
  at zero: flow is the input of this model, so only pressure can deviate.
  The thresholds are synthetic labels, not clinical cut-offs."

**7. (Optional) The boundary case.**
- **Do:** Open **Patient B - typical stent result** (0.85) from the list.
- **Screen:** ML says **healthy** at about 0.68; Comparison says **!
  deviating** at ratio **1.10x**.
- **Say:** "12% residual sits just above the 10% healthy/mild line. The
  classifier calls it healthy with low confidence; the comparison puts it
  just over the threshold. That is the documented healthy/mild boundary in
  `docs/limitations.md`."

## Part 4 — Continuous monitoring (3:00–4:20)

**8. Let one session run past 60 seconds.**
- **Do:** Leave the failing-stent session running while answering a
  question; point to the clock.
- **Screen:** The Comparison panel's clock passes **01:00** and keeps
  going. The charts keep scrolling as a rolling window of the last 600
  frames; there is no jump where the stored beats repeat. Status and ratio
  stay steady.
- **Say:** "The old dashboard stopped after ten seconds. Now monitoring runs
  until you stop it. Because the waveform is periodic, the backend repeats
  whole cardiac cycles, so time keeps counting up with no seam — a test run
  past 120 seconds crossed 15 loop boundaries with no jump larger than an
  ordinary frame-to-frame change."

**9. Stop.**
- **Do:** Click **Stop**.
- **Screen:** Status `stopped`; **Monitoring Session** shows `stopped` with
  an end time. Charts keep the last window.
- **Say:** "Stopping — or simply closing the page — ends both the stream and
  the recorded monitoring session, so nothing keeps running unwatched."

## Part 5 — Closing (4:20–5:00)

**10. Summarise what it is and is not.**
- **Do:** Scroll back to the top.
- **Screen:** The disclaimer banner.
- **Say:** "StentGuard is an end-to-end research prototype: a 0D,
  physics-inspired blood-flow model, a synthetic dataset and classifier,
  and a continuous patient-versus-healthy-reference monitor. It is not CFD,
  it does not simulate stent mechanics, the patients are synthetic, and it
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
