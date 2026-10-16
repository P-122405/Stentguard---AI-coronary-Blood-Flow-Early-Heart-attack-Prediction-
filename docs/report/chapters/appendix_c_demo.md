# Appendix C — Demonstration script

This appendix gives the steps for presenting the monitoring dashboard live, in about five minutes. Each step gives what to do, what appears on the screen and what to say. The timeline values in Part 4 are those recorded in Table 8.6 of Chapter 8, so this appendix and the results chapter agree. Times are simulated seconds, as shown on the comparison panel's clock.

## C.1 Part 1: start and seed (before the audience arrives)

1. **Start the application.** Run the start script for the platform (Section B.1). The launcher prints one line for each step, and the browser opens the dashboard at http://127.0.0.1:8000. The first run takes several minutes, and later runs are quick.
2. **Check the dashboard.** The disclaimer banner, the status strip and the Patients list with seven cards should be visible. Each card shows a status badge, with the ratio against the healthy reference: within healthy range for Patients A, E, F and G at their start, deviating for Patient B, deviating for Patient C, and significantly deviating for Patient D. Patients E, F and G carry a PROGRESSIVE tag. If the status strip says the model is not loaded, start any patient once: the model loads on the first monitoring run.

Say: seven synthetic patients, all with the same 80 % lesion and a deployed stent. Patients A to D differ in how well the stent opened the artery, and Patients E, F and G have stents that re-narrow during monitoring, each at its own speed. Nothing shown is a real patient or a measurement.

## C.2 Part 2: Patient A tracks the healthy reference

3. **Open Patient A.** Monitoring starts by itself. The stented vessel is drawn beside the healthy reference, at one scale. The comparison panel shows within healthy range, with a pressure drop of 1.03 times the healthy reference and a stable trend. Scroll to the metrics: the deviation chart stays just under the 1.08 line.

Say: the reference is the same vessel simulated with no lesion and no stent. A well-deployed stent tracks it almost exactly.

## C.3 Part 3: Patient D is a failed stent

4. **Open Patient D.** The minimum lumen is 1.76 mm, a narrowing of 56 %. The status is significantly deviating, at 4.85 times the healthy reference. The trend is stable, because the stent is not changing, and the narrowing chart is flat with no simulated progression.

Say: that is what a failed stent looks like here, with a fifth of the healthy lumen and about five times the pressure drop. It is a fixed state. Next is a patient whose stent fails while we watch.

## C.4 Part 4: Patient E, a stent that re-narrows

Patient E's stent effectiveness falls from 0.90 to 0.25 over 120 s on a sigmoid curve, so it declines slowly at first, fastest in the middle and slowly at the end. It starts within the healthy range, so both status changes happen live, and each raises its own banner.

Table C.1 shows the status changes that the presenter should expect, from the recorded run in Table 8.6.

*Table C.1 Expected status changes during Patient E's progression.*

| Simulated time | Narrowing | Pressure-drop ratio | Status | Event |
|---|---|---|---|---|
| 20.6 s | 9.4 % | 1.073 | within healthy range | First trend warning: 6 s to the 1.08 threshold |
| 24.65 s | 10.1 % | 1.080 | deviating | First banner |
| 40.5 s | 15.9 % | 1.150 | deviating | ML class changes to mild |
| 63.8 s | 38.1 % | 1.874 | deviating | Second trend warning: 28 s to the 3.25 threshold |
| 77.40 s | 50.3 % | 3.316 | significantly deviating | Second banner |
| 120 s | 60.0 % | 6.706 | significantly deviating | Final value reached, holding |

The dashboard displays the first status time as 24.6 s, because its display rounds the value down. The recorded event time is 24.65 s, and the report uses that value throughout. The second banner's time is shown as 77.4 s, which is the same value.

5. **Set the scene (clock 00:00 to 00:20).** Open Patient E. It shows within healthy range, with a ratio of 1.06 and 8 % narrowing, and the progression line reads "narrowing 8.0 % and tightening".

Say: Patient E starts as a good stent, with 8 % of the lesion left and within the healthy range. Over the next two minutes its effectiveness is scheduled to fall from 0.90 to 0.25. That is a time-compressed, synthetic stand-in for in-stent restenosis, not a model of how fast it really happens.

6. **The first status change (about 24.65 s).** A trend warning appears first, at about 20.6 s. At 24.65 s the ratio passes 1.08 and a banner appears at the top of the monitor, saying the status changed from within healthy range to deviating. The badge changes to deviating and the Events list gains a warning.

Say: the pressure drop is now 8 % above the reference, and the status has moved from within range to deviating. Then dismiss the banner.

7. **The classifier changes (about 40.5 s).** The classifier moves from healthy to mild at 15.9 % narrowing.

Say: the training labels put that boundary at 10 %, so the classifier is a few points late. This is the known healthy and mild weakness of the model (Section 9.1.2).

8. **The climb and the second warning (about 50 s to 63.8 s).** Both charts show the narrowing rising past 20 % and 30 %, with the ratio curving up through the deviating band. At 63.8 s the trend reads a crossing of 3.25 in about 28 s, and a second trend warning is logged.

Say: a third of the lesion is back and the pressure drop is 1.6 times the reference. Then, at the warning: on a straight line the next threshold is under 30 seconds away, and the curve is still steepening, so the real crossing comes sooner.

9. **The second status change (77.40 s).** The classifier moves to moderate, and at 77.40 s the ratio passes 3.25 at 50.3 % narrowing. A second banner appears, with a double border, saying the status changed from deviating to significantly deviating. The Events list gains a critical event. Dismiss the banner.

Say: half the lesion is back, the pressure drop is past three and a quarter times the reference, and the status has changed a second time while we watched. The trend warning came about 14 seconds before it.

10. **Holding at the end (about 120 s).** The ratio keeps climbing in the top band, which has no estimate because there is no higher threshold. At 120 s the progression reads final value reached, holding, at 60 % narrowing and a ratio of 6.71.

Say: the schedule has finished, with 60 % narrowing and a pressure drop nearly seven times the reference. Monitoring would carry on at that state until it is stopped.

11. **Stop.** Click Stop. The status becomes stopped and the session records an end time.

Say: stopping, or closing the page, ends the stream and the recorded session.

## C.5 Part 5: closing

The optional ward view comes before the closing. Its steps are in `docs/demo_script.md` (W1 to W3). The ward starts one monitoring session for each of the seven patients, raises the alarms of Section 5.8 at once for Patients B, C and D, and shows an acknowledged alarm that stays on screen.

12. **Summarise.** Scroll to the top and point at the disclaimer.

Say: StentGuard is an end-to-end research prototype. It has a zero-dimensional, physics-inspired blood-flow model, a synthetic dataset and classifier, and a continuous monitor that compares a patient with a healthy reference and can play a prescribed, time-compressed progression. It is not CFD, it does not simulate stent mechanics or biology, the patients are synthetic, and it is not a medical device.

## C.6 Likely questions

Q1. **Why a Random Forest rather than the other two models?** All three candidates had their hyperparameters fixed in advance and were trained on the training split and scored on the validation split only. The Random Forest had the highest validation macro-F1, 0.860, against 0.854 for gradient boosting and 0.573 for logistic regression. Macro-F1 was the selection measure declared in advance, so the choice was mechanical.

Q2. **Why a zero-dimensional model instead of CFD?** The question is whether a classifier can recognise flow states from pressure and flow signals, not whether it can resolve a three-dimensional flow field. A resistance model keeps the chain from stenosis to effective radius, to resistance, to pressure drop, explicit and testable, and fast enough to generate 280 runs and stream live. The costs are stated: there is no spatial field, no turbulence, a rigid wall, a single-harmonic waveform and a fixed outlet pressure.

Q3. **How was data leakage prevented?** Two ways. The ground-truth columns, such as the stenosis percentage, the effective radius and area, the total resistance and the stent fields, are kept as metadata only, and a check raises an error if any of them reaches the feature matrix. The split unit is the case rather than the row, so overlapping windows from one run, or a pre-stent and post-stent pair, can never fall in both training and test data.

Q4. **Why was the test set evaluated only once?** If test scores influenced the choice of model, the test number would become a second validation score and overstate performance. The winner was fixed on validation alone, refitted on training and validation together, and scored on the test split exactly once: an accuracy of 0.9225 and a macro-F1 of 0.9242 over 387 windows. The trade-off is a single test number with no variance estimate.

Q5. **What does the confidence figure mean?** It is the average, over the 300 trees of the forest, of each tree's probability for the predicted class. It measures how strongly the forest agrees on synthetic data. It is not a clinical probability and not a calibrated risk. A confidence of about 0.68 for the 0.85-effectiveness patient means the forest is split near the healthy and mild boundary.

Q6. **Why does the 0.85-effectiveness patient come out healthy when its label is mild?** The residual narrowing is 80 % × (1 − 0.85) = 12 %, just above the 10 % healthy and mild cut-off. All of the test-set error, 30 of 387 windows, is healthy and mild confusion, so this boundary case is a known weakness of the model, not a new fault.

Q7. **How is the stent modelled?** As a single parameter substitution: the residual narrowing equals the pre-stent stenosis multiplied by (1 − effectiveness), and the result runs through the same simulator. There is no strut geometry, no deployment mechanics and no tissue response.

Q8. **Why does logistic regression do so badly?** Its validation macro-F1 is 0.573, against about 0.86 for both tree ensembles. That suggests the relationship between the features and the classes is not linear in this feature space. Resistance scales with the inverse fourth power of the radius, for one thing. Leakage is checked separately, so the gap is not a sign of a labelling error.

Q9. **Is the result reproducible?** The committed experiment record was produced under Python 3.12.3, with model hash 24f73474…, while the locked requirements pin the Python 3.11.9 environment used for development and this demonstration, which gives model hash 6dc2c742…. Both environments give identical validation and test metrics. Only the serialised model's hash and timestamps differ.

Q10. **Would this work on real patients?** That has not been established. Every training row and every evaluation label comes from the same synthetic simulator, so the reported metrics measure agreement with that simulator, never with real outcomes.

Q11. **How is the healthy reference computed?** When monitoring starts, the backend takes the patient's own configuration (the same vessel radius and length, heart rate, inflow and duration), sets the stenosis to zero and removes the stent, and runs it through the same simulator. Both runs share one time grid, so each frame pairs the patient and the reference at the same instant. The reference is a simulated comparator, never a real patient or a population norm.

Q12. **Why does continuous streaming repeat cardiac cycles?** The simulator computes a whole trajectory in one algebraic pass, so nothing evolves between beats. After the warm-up beats the trajectory is a steady periodic state, and the backend repeats the largest whole number of cycles the run contains. The loop is a whole number of periods, so there is no jump at the seam. The trade-off is that a long session shows the same beat repeated.

Q13. **Why are the absolute pressure curves almost identical?** In this model the inlet pressure is the fixed outlet pressure plus the pressure drop, and the fixed reference pressure is 60 mmHg for both the patient and the healthy reference. The drop is the flow multiplied by the total resistance, and the flow is the same waveform for both runs. The healthy drop peaks at about 0.47 mmHg, and the failing stent at 56 % residual narrowing raises it to about 2.27 mmHg. The two inlet curves therefore differ by at most 1.8 mmHg on top of 60 mmHg, about 3 %. That is why the dashboard leads with the pressure drop, the velocity at the narrowing and their ratio to the reference.

Q14. **How is the progression modelled?** As a prescribed schedule, not as biology. The stent's effectiveness declines from its starting value to its final value over a set number of seconds, linearly or on a sigmoid. At the start of a session the backend precomputes one step per heartbeat, each an ordinary run of the same simulator, and no step changes the residual narrowing by more than one percentage point. The time scale is arbitrary and compressed.

Q15. **Why do the steps switch at heartbeat boundaries?** So that the change never shows as a glitch. Each step is a steady periodic trajectory, so switching in the middle of a beat would splice two waveforms at an arbitrary point. Switching at the flow minimum keeps the waveform's shape. Across Patient E's whole progression, the largest jump at a switch is about 15 % of the largest frame-to-frame jump inside one heartbeat, and a test asserts that it never exceeds the in-beat jump.

Q16. **What does the trend estimate mean, and what does it not mean?** It is the slope of the pressure-drop ratio over the last 10 simulated seconds, and, when the ratio is rising and below the top threshold, the time a straight line at that slope would take to reach the next threshold. It is arithmetic on the last 10 seconds and has no validated predictive value. On Patient E it said 28 s at 63.8 s, and the crossing came about 14 s later, at 77.40 s, because the curve was still steepening.
