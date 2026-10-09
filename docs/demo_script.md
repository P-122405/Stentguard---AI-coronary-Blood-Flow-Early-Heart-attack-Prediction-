# StentGuard — 5-Minute Live Demo Script

A numbered walkthrough for presenting StentGuard live. Each step gives
**(a) Do:** what to click or type, **(b) Screen:** what appears, and
**(c) Say:** one or two sentences to say out loud.

Every number in this script comes from the code, the committed
`experiments/` records, `config/scenarios/*.yaml`, or the docs it cites.
The per-preset predictions and confidences are the values observed in the
2026-10-08 end-to-end verification run against the frozen
`random_forest_v1` model.

Rough timing: setup 0:00–0:30, presets 0:30–2:30, clinical flow
2:30–4:30, closing 4:30–5:00.

---

## Part 1 — Start the system (before the audience arrives, or 0:00–0:30)

**1. Start the backend.**
- **Do:** In a terminal at the repository root, with the virtual
  environment active:
  ```bash
  uvicorn backend.app.main:app --reload
  ```
- **Screen:** Uvicorn reports it is serving on `http://127.0.0.1:8000`.
- **Say:** "The backend is a FastAPI service that runs the simulator,
  streams it over a WebSocket, and scores it with a frozen
  machine-learning model."

**2. Start the frontend.**
- **Do:** In a second terminal:
  ```bash
  cd frontend
  npm run dev
  ```
  Then open `http://localhost:5173` in the browser.
- **Screen:** The StentGuard dashboard loads.
- **Say:** "The frontend is a React and TypeScript dashboard that talks to
  that backend."

## Part 2 — Orientation (0:30–0:50)

**3. Point out the disclaimer banner.**
- **Do:** Point to the banner at the top of the page.
- **Screen:** "**Not a medical device.** StentGuard is an educational and
  research simulation prototype…" The banner is always shown.
- **Say:** "Everything on this screen comes from a simplified simulation
  and a classifier trained only on synthetic data. Nothing here is a
  measurement from, or a diagnosis of, a real patient."

**4. Point out the status strip.**
- **Do:** Point to the backend status card.
- **Screen:** `Status: ok (model loaded: true)`; **Model**
  `random_forest_v1 (random_forest)`; **Dataset** `0.1.0`.
- **Say:** "The backend loaded the frozen Random Forest at startup. It was
  trained on dataset version 0.1.0: 280 simulation runs, 2,758 feature
  windows, generated with seed 20260823."

## Part 3 — Preset scenarios (0:50–2:30)

**5. Run the healthy preset.**
- **Do:** In **Live Vessel Monitor**, choose **Scenario → healthy** and
  click **Start**.
- **Screen:** The vessel canvas shows a uniform 2.0 mm-radius vessel. The
  pressure and flow charts trace a pulsatile waveform at 75 bpm. About
  3.2 simulated seconds in (2 warm-up cycles plus one 2-cycle feature
  window), **ML Assessment** shows **healthy** (95.0% confidence in the
  verification run).
- **Say:** "Flow is the driven quantity. Pressure is derived from it
  through a Poiseuille-style resistance. The model waits for a full
  feature window before it predicts anything."

**6. Run the severe preset.**
- **Do:** Click **Stop**, choose **Scenario → severe**, and click
  **Start**.
- **Screen:** The canvas shows the vessel narrowing at the 6 mm stenosis
  (80% severity). The pressure trace rises because the inlet pressure must
  overcome the extra stenosis resistance. **ML Assessment** changes to
  **severe** (100.0% confidence).
- **Say:** "At 80% narrowing the effective radius drops to a fifth.
  Resistance scales with one over radius to the fourth, so the pressure
  drop across the lesion jumps. The classifier picks that up from the
  pressure, flow and velocity features alone. It never sees the stenosis
  percentage itself."

**7. Run the stented preset and explain the boundary case.**
- **Do:** Click **Stop**, choose **Scenario → stented**, and click
  **Start**.
- **Screen:** The pressure trace drops back close to the healthy one, and
  the narrowing on the canvas is much smaller. **ML Assessment** shows
  **healthy** at about **68%** confidence (67.7% in the verification run).
- **Say:** "This is the same 80% lesion with a stent of effectiveness
  0.85, which leaves 80 × 0.15 = 12% residual narrowing. By our synthetic
  labelling, 12% is mild, but it sits right at the 10% healthy/mild
  boundary. The model reads it as healthy with only about 68% confidence.
  That is exactly the healthy/mild confusion documented in
  `docs/limitations.md`: all 30 test-set errors out of 387 are between
  those two classes, while moderate and severe are perfectly separated. We
  deliberately did not retrain to hide this."

## Part 4 — Clinical, patient-linked flow (2:30–4:30)

**8. Create the patient and procedure.**
- **Do:** Click **Stop**. In **Clinical Context**, type `Demo Patient A`
  in **New patient label** and click **Create patient**. Keep the default
  procedure type (`diagnostic_angiography`) and target vessel (`LAD`), then
  click **Create procedure**.
- **Screen:** The patient header shows *Demo Patient A*, and the
  procedure summary appears.
- **Say:** "This is the clinical record layer, stored in SQLite: patients,
  procedures, vessels, lesions, stents, and monitoring sessions."

**9. Create the vessel and an 80% lesion.**
- **Do:** Keep the vessel defaults (`LAD segment 1`, radius `2.0` mm,
  length `40.0` mm) and click **Create vessel**. Set **Lesion severity
  (%)** to `80`, keep length `6.0` mm, and click **Add lesion**.
- **Screen:** The vessel summary shows one lesion at 80% severity.
- **Say:** "These recorded values now drive the physics directly. The
  session's simulation is built from this vessel's radius and length and
  its most recent lesion."

**10. Start monitoring and show the severe event.**
- **Do:** Click **Start Monitoring**. The button is relabelled because a
  patient is selected.
- **Screen:** **Monitoring Session** shows `running`, and the scenario
  label reads `Clinical: LAD segment 1`. **ML Assessment** shows
  **severe** (100.0% confidence in the verification run). The **Events**
  timeline gets a `flow_state_severe` entry.
- **Say:** "Each measurement and prediction is persisted against this
  monitoring session. The event fires once, on the transition into the
  severe class, not on every frame."

**11. Add a deployed stent and show the improvement.**
- **Do:** Click **Stop**. Keep the stent defaults (`Generic DES
  3.0x18mm`, **Effectiveness (0-1)** `0.85`) and click **Add stent**. The
  stent is recorded as `deployed` by default. Then click **Start
  Monitoring** again.
- **Screen:** The new session on the same vessel shows a lower pressure
  drop and a much smaller narrowing. **ML Assessment** changes from
  **severe** to **healthy** at about 68% confidence, the same 12%-residual
  boundary case as step 7.
- **Say:** "Same patient, same vessel. The only change is a deployed stent
  in the record. The simulation applies it as a residual-stenosis
  substitution, and the prediction improves from severe to the
  healthy/mild boundary."

**12. Stop the session.**
- **Do:** Click **Stop**.
- **Screen:** **Monitoring Session** shows `stopped`.
- **Say:** "Stopping the stream also closes the linked monitoring session
  and records its end time."

## Part 5 — Closing (4:30–5:00)

**13. Summarise what it is and is not.**
- **Do:** Return to the top of the page.
- **Screen:** The disclaimer banner.
- **Say:** "StentGuard is an end-to-end research prototype: a 0D,
  physics-inspired, algebraic blood-flow model; a reproducible synthetic
  dataset; a validated ML classifier; and a live clinical-style dashboard.
  It is not CFD, it does not simulate stent mechanics, it is not
  patient-specific, and it is not a medical device."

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
is not a calibrated risk. For example, 67.7% on the stented case means
the forest is split near the healthy/mild boundary.

**Q6. Why does the stented case come out as "healthy" when its label is
mild?**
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
Results are deterministic for a fixed seed and the pinned library
versions in `requirements-lock.txt`. Metrics reproduce across versions,
but artifact hashes and `created_at` timestamps do not. Regenerating with
seed 20260823 on a different scikit-learn version gave exactly the same
validation and test metrics but a different model-file hash
(`docs/ml_methodology.md` §9).

**Q10. Would this work on real patients?**
That has not been established. Every training row, and every evaluation
label, comes from the same synthetic simulator, so all reported metrics
measure agreement with that simulator, never with real outcomes
(`docs/limitations.md`).
