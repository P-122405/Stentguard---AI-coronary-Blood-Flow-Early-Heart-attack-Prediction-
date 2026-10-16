# Chapter 9 — Limitations and Future Work

This chapter states what the project cannot show. Section 9.1 groups the limitations by area and, for each, says what it means for the claims the project can make. Section 9.2 lists only the future work that the project's own design documents already name. Within each group the most consequential limitation comes first. Seven of them bear most directly on what the results can support: the training data is synthetic only; the physics model is zero-dimensional with no spatial flow field; there is a single train, validation and test split; the calibration figures are measured in-sample; the session store is held in memory; the progression is a prescribed schedule rather than biology; and there is no authentication. The ward and its alarms, and the blood-flow animation, add limitations of their own, which are set out in Sections 9.1.6 and 9.1.7.

## 9.1 Limitations

### 9.1.1 Simulation model

**The model is zero-dimensional and has no spatial flow field.** The coronary segment is treated as a single lumped element with an algebraic resistance. The model does not solve the Navier–Stokes equations, so it produces no pressure, velocity or wall-shear field across the lesion [13], [14]. The only spatial quantities it reports are the pressure drop across the vessel and the velocity at the narrowest section, both obtained from a Hagen–Poiseuille relation [7], [8]. The claim the project can make is that the model reproduces the direction and the approximate size of the pressure and velocity changes that narrowing produces. It cannot say where in the segment the flow is disturbed, and it says nothing about wall shear stress.

**The remaining simplifications limit the range of cases covered.** The model has one vessel with no branches, a single-harmonic sinusoidal inflow, a fixed reference outlet pressure, and a lesion that cannot reach complete occlusion. A stent is represented as a change in residual narrowing, not as a strut geometry. Each of these choices restricts the situations that the output describes.

**The parameters are not fitted to patients.** The vessel radius, length, blood viscosity and resistance values are order-of-magnitude choices, supported by the textbook and literature sources in Chapter 5 but not estimated from measurements of any individual [7], [8], [21], [24]. The four stented demonstration patients share the same 2.0 mm vessel and the same 80 % lesion of 6 mm, so their comparison isolates the effect of the stent. It does not describe any real patient.

### 9.1.2 Data and machine learning

**The training data is entirely synthetic.** All 280 simulation runs, which produce 2,758 feature windows, come from seeded parameter sweeps of the physics model. The severity classes are defined by thresholds chosen for this project. The test accuracy of 0.9225 therefore measures agreement with those synthetic labels. It does not measure agreement with flow states recorded in patients, and this is the most important limitation in the report.

**There is one split, and the test split is evaluated once.** The 240 unique cases are divided by case into 167 training, 37 validation and 36 test cases, which give 1,938, 433 and 387 feature windows. The test split was evaluated once, after the model was fixed, and the result is a single number with no spread attached. A different split could give a different number, and the report cannot estimate how large that difference would be. The small number of cases is the reason: with 36 test cases, one case changes the result noticeably.

**The healthy and mild classes are confused.** On the test split, 21 of 96 healthy windows were predicted as mild, and 9 of 104 mild windows were predicted as healthy. The moderate and severe classes were classified without error. The same boundary appears in a live run. Patient B's 12 % residual narrowing gives a pressure-drop ratio of 1.10, which the physics comparison labels as deviating, while the classifier reports healthy with 0.68 confidence. The interface shows both results and labels the disagreement, rather than choosing one.

**The calibration figures are in-sample.** The stored Brier scores and reliability curves score the served model against the validation split. That model was refitted on the training and validation splits together, so the validation data was used in fitting it, and the figures are optimistic. The confidence shown in the interface is an uncalibrated share of forest votes. A confidence of 0.68 means that this share of trees voted for the class; it is not the probability that the flow state is correct. The test split was deliberately not reused to recompute the calibration.

### 9.1.3 Validation

**There is no physiological ground truth.** The project holds no measured pressure, flow or velocity from any real vessel with which to compare the model. The automated tests, 1,738 for the backend, simulation and machine-learning code and 466 for the frontend, show that the code behaves as its design states. They do not show that the design matches biology. The report therefore makes claims about the internal consistency of the model and its agreement with its stated equations, and it makes no claim about its accuracy in patients.

### 9.1.4 Progression and trend

**The progression is a prescribed schedule.** In the demonstration, Patient E's stent effectiveness falls from 0.90 to 0.25 over 120 s on a sigmoid shape, which raises residual narrowing to 60 %. The schedule was chosen so that a status change can be shown live. It is not a model of in-stent restenosis, which develops over months and depends on biological processes that the project does not represent. The time scale is compressed by design, so the simulated seconds correspond to no real interval.

**The trend warnings are linear extrapolations, and both examples in the run predicted the crossing too late.** The warning at 20.6 s predicted that the ratio would reach the 1.08 threshold in about 6 s, that is at about 26.6 s. The crossing happened at 24.65 s, before the predicted time, so the warning overestimated the time remaining. The warning at 63.8 s predicted that the ratio would reach 3.25 in 28 s, that is at about 91.8 s. The crossing happened at 77.40 s, again before the predicted time. A straight line gives no validated forecast for a curve that is not linear, and the warnings should be read as a display of the recent trend.

### 9.1.5 Monitoring and deployment

**The session store is held in memory.** Active monitoring sessions and the loaded model live in the memory of the backend process. A restart removes every active session. A monitoring record can remain in the database after its live session has gone, and the interface then reports it as stale. Nothing restores a session automatically. Persistence was left out of the minimum viable scope.

**There is no authentication or authorisation, and no rate limit.** Any client that can reach the port can read the data and start or stop a session. The application is intended to run on one machine, bound to the loopback address 127.0.0.1. This is acceptable for a local demonstration, and it would not be acceptable for a shared or networked deployment.

**The server is a single process without concurrency hardening.** It is run as one process, in a configuration suited to development, and its session state is not shared between processes. Alerts are shown per browser view, so a second open browser does not receive the first browser's banners.

**The system is non-clinical by construction.** The status thresholds of 1.08 and 3.25 on the pressure-drop ratio are synthetic, and they depend on the geometry of the simulated vessel. Every response that carries a prediction includes a disclaimer, and the interface states that the application is a research prototype.

### 9.1.6 The ward and its alarms

**The ward runs on one machine, with its runners in memory.** The seven patient runners and the alarm state live in the memory of the backend process, as the single-patient sessions do. A restart clears the ward, and the alarm history that remains in the database is the record of the earlier run only. The ward does not resume after a restart.

**The alarm thresholds are synthetic and the alarms are not a clinical alarm system.** Alarms follow the comparison status of the simulated patient, with the synthetic thresholds of Section 5.4, and the rules of Section 5.8. The ward says so on screen, and the alarm sound and the notifications are a demonstration of how a monitor would signal a change, not a tested alarm system. No alarm limit has been set against any clinical standard, and no alarm has been validated for clinical use.

**The audio and the notifications were tested only in the browser used for the report.** The alarm tones are made with the Web Audio API, and the desktop notifications with the browser's notification interface. Browsers differ in when they allow sound, in how they treat a background tab, and in whether they show notifications. The report does not test the audio or the notifications across browsers, and a user on another browser may hear a different sound or none.

**The processor load grows with the number of patients.** The batching of Section 6.3.11 reduced the load for seven patients from between 107 % and 121 % of one core before the change to between 43 % and 66 % after it (Table 8.8). The report measured seven patients only. Each further patient adds a runner that computes a frame 25 times a second, and the load is expected to grow with that number, so a ward larger than the one in the demonstration has not been measured and would need its own measurement.

**The ward's timing follows the read rate of the ward summary.** The ward reads each patient's latest frame every 0.25 s, so an alarm is raised on the first read after the status changes. The measured alarm times of Table 8.7 agree with the reference times to within 0.5 s, and a finer timing would require a different design.

### 9.1.7 The blood-flow animation

**The animation shows the mean speed only.** The model has one mean speed for each cross-section, from the conservation of mass (Section 5.7). The particles move at that speed and do not show a velocity profile. There is no parabolic profile, no slower flow near the wall, no turbulence and no recirculation, because the model has none of these. A reader should not take the particles as a picture of how blood moves inside the lumen.

**The animation is slowed ten times for visibility.** The particles move at one tenth of the speed that the flow would imply in real time. The caption says so, and the relative speeds of the healthy and the stented vessel are correct, but the absolute speed on screen is not the speed of blood.

**The particles are not blood cells.** They are a visual aid for the flow of the model. The animation does not represent cells, plasma or any other component of blood.

## 9.2 Future work

**Windkessel compliance and the Young–Tsai stenosis loss.** The architecture draft proposes two additional terms. The first is a compliance element, a Windkessel, which would let the shape of the pressure waveform depend on arterial elasticity [11]. The second is the Young–Tsai form of the pressure loss across a stenosis [2], which would make that loss depend on the flow in a published form. The present model uses a fixed resistance only. Both terms would change the physical output, so each would need its own validation before its results were used.

**Pressure-ratio regression.** The architecture draft defines a second task that predicts the pressure ratio directly instead of a class. A continuous output would replace the threshold rules, which currently only approximate the ratio. It would also show whether the healthy and mild confusion in Section 9.1.2 comes from the classification step or from the features themselves.

**Cross-validation and a held-out calibration set.** One split gives one test number with no spread. Repeated cross-validation over cases would give a range of scores, and it would show how much the reported result depends on the particular split. A separate calibration set, used neither for training nor for model selection, would let the calibration be measured out of sample, which the present in-sample figures cannot do.

**A persistent session store and authentication.** Saving sessions to a database would let a monitor survive a restart, instead of being lost with the process. Authentication and authorisation would allow the application to be used beyond a single machine. Both are needed before the system is used for anything other than a single-user demonstration.

**Validation against real data before any clinical claim.** No measurement from a real patient has been used in the project. Before any statement about accuracy in patients, the physics model would have to be compared with measured pressure, flow or velocity data, and the classifier with labelled patient data, obtained under the approvals that such data requires. Until that work is done, the outputs of the project remain a research and teaching simulation.
