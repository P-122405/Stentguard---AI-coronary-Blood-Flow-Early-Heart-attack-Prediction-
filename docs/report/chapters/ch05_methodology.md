# Chapter 5 — Methodology

This chapter sets out the method in the order in which it is applied. Section 5.1 gives the physical model and its assumptions. Section 5.2 describes how the labelled dataset is generated and split. Section 5.3 describes the classifier and the protocol that selected it. Section 5.4 defines the healthy reference and the pressure-drop ratio that the monitor compares against it. Section 5.5 describes how a session is streamed, Section 5.6 describes the prescribed progression and the trend estimate, Section 5.7 describes the blood-flow visualisation, and Section 5.8 gives the rules of the ward alarms. Every equation is numbered in order of appearance, and every symbol is defined immediately after the equation in which it first appears.

## 5.1 Physics model

The vessel is a single rigid, straight, cylindrical segment of length $L$ and baseline radius $r_0$. A lesion of length $L_s$ lies within it. The lesion narrows the lumen by a percentage $s$ of its diameter. Because the radius is half the diameter, the radius is reduced by the same percentage, and the lumen area falls as the square of the remaining radius. The cross-sectional area of a lumen of radius $r$ is

$$
A = \pi r^2 \qquad (5.1)
$$

where $A$ is the cross-sectional area (m²) and $r$ is the radius (m). The effective radius of the narrowed lumen is

$$
r_{\mathrm{eff}} = r_0\left(1 - \frac{s}{100}\right) \qquad (5.2)
$$

where $r_{\mathrm{eff}}$ is the effective radius (m), $r_0$ is the baseline radius (m) and $s$ is the stenosis percentage, with $0 \le s < 100$. The resistance of the whole segment at its healthy radius is given by the Hagen–Poiseuille form for a cylinder,

$$
R_{\mathrm{base}} = \frac{8\,\eta\,L}{\pi\,r_0^{4}} \qquad (5.3)
$$

where $R_{\mathrm{base}}$ is the baseline resistance (Pa·s/m³), $\eta$ is the dynamic viscosity of blood (Pa·s), and $L$ is the vessel length (m). The lesion adds a further resistance over its own length, obtained from the same formula family applied to the narrowed radius and the lesion length:

$$
R_{\mathrm{extra}} = \frac{8\,\eta\,L_s}{\pi}\left(\frac{1}{r_{\mathrm{eff}}^{4}} - \frac{1}{r_0^{4}}\right) \qquad (5.4)
$$

where $R_{\mathrm{extra}}$ is the additional resistance from the narrowing (Pa·s/m³) and $L_s$ is the lesion length (m). The total resistance is

$$
R_{\mathrm{total}} = R_{\mathrm{base}} + R_{\mathrm{extra}} \qquad (5.5)
$$

with $R_{\mathrm{total}}$ in Pa·s/m³. Because $R_{\mathrm{extra}}$ is zero when $r_{\mathrm{eff}} = r_0$, a vessel with no narrowing is reproduced exactly, not approximately. The inlet flow is a single-harmonic waveform around a mean value,

$$
Q(t) = \bar{Q}\left(1 + \alpha \sin\frac{2\pi t}{T}\right), \qquad T = \frac{60}{\mathrm{HR}} \qquad (5.6)
$$

where $Q(t)$ is the flow (m³/s) at time $t$ (s), $\bar{Q}$ is the mean flow (m³/s), $\alpha$ is the dimensionless waveform amplitude, $T$ is the cardiac period (s) and $\mathrm{HR}$ is the heart rate (beats per minute). The pressure drop across the segment is flow multiplied by resistance, so that the total pressure drop is

$$
\Delta P(t) = Q(t)\,R_{\mathrm{total}} \qquad (5.7)
$$

where $\Delta P(t)$ is the pressure drop (Pa), and its baseline and lesion parts are obtained by replacing $R_{\mathrm{total}}$ with $R_{\mathrm{base}}$ and $R_{\mathrm{extra}}$. The inlet pressure is the fixed downstream reference pressure plus this drop,

$$
P_{\mathrm{in}}(t) = P_{\mathrm{ref}} + \Delta P(t) \qquad (5.8)
$$

where $P_{\mathrm{in}}(t)$ is the inlet pressure (Pa) and $P_{\mathrm{ref}}$ is the fixed reference pressure (Pa). Velocities follow from flow and area, in the healthy segment and at the narrowing,

$$
v_0(t) = \frac{Q(t)}{A(r_0)}, \qquad v_{\mathrm{s}}(t) = \frac{Q(t)}{A(r_{\mathrm{eff}})} \qquad (5.9)
$$

where $v_0$ and $v_{\mathrm{s}}$ are the healthy and narrowed velocities (m/s). Pressure is therefore derived from flow and never generated independently, and every quantity follows from the relations above.

A stent is represented by a single parameter. A stent of effectiveness $e$, with $0 \le e \le 1$, reduces a pre-stent stenosis $s_{\mathrm{pre}}$ to a residual value,

$$
s_{\mathrm{res}} = s_{\mathrm{pre}}\,(1 - e) \qquad (5.10)
$$

where $s_{\mathrm{res}}$ is the residual stenosis percentage. The post-stent run is then computed by the same simulation as any other run, with $s_{\mathrm{res}}$ in place of $s$. Stenting is a change of input, not a different code path. The model has no strut geometry, deployment mechanics, tissue response or thrombosis, and the stent parameter is a conceptual summary of a successful procedure only.

The model rests on the following assumptions, each of which limits the claims that can be made from it.

1. The fluid is Newtonian and incompressible, and the flow is laminar and fully developed, as in the Hagen–Poiseuille law [7].
2. The vessel is rigid during a run. There is no compliance and no fluid–structure interaction.
3. The vessel is one lumped segment with no branches and no spatial discretisation along its length.
4. The lesion is one lumped region of uniform narrowing over its length, not a resolved throat, entrance and exit.
5. The inlet flow is a single-harmonic sinusoid, a deliberate simplification that is not fitted to any measured or patient-derived waveform.
6. The downstream circulation is collapsed into one fixed reference pressure. There is no Windkessel element and no autoregulation.
7. Flow is unidirectional. Because $0 \le \alpha < 1$, the flow is positive at every instant, so reverse flow is never reached.
8. Complete occlusion, $s = 100$, is excluded, because the resistance becomes unbounded as $r_{\mathrm{eff}}$ tends to zero.

Table 5.1 gives the parameters used by the default vessel, their values and their provenance. Each value is tagged in one of three ways. A **literature-inspired** value is an order of magnitude taken from commonly cited haemodynamic work and not fitted to any dataset. A **model assumption** is a value chosen for numerical or behavioural convenience. A **synthetic experiment** value is an illustrative choice that is plausible in order of magnitude. None of these values is a clinical measurement.

*Table 5.1 Model parameters, defaults and provenance.*

| Symbol | Parameter | Default | Unit | Provenance | Source |
|---|---|---|---|---|---|
| $r_0$ | Baseline radius | 2.0 | mm | Order-of-magnitude choice; calibrated on 2026-08-23 | [21] reports measured lumen diameters of normal human coronary arteries; the default is not taken from it. [7], [8] support the order of magnitude |
| $L$ | Vessel length | 40.0 | mm | Synthetic experiment | Model defaults |
| $L_s$ | Lesion length | 6.0 | mm | Synthetic experiment | Model defaults |
| HR | Heart rate | 75 | bpm | Model default, not a quoted norm. Adult resting norms differ between sources: [22] addresses what counts as a normal resting rate (its full text was not accessed), and [23] reports rising risk above 60 bpm and a tachycardia threshold of 90 to 100 bpm; 75 bpm lies between these points | [22], [23] |
| $\bar{Q}$ | Mean flow | 2.0 | mL/s | Synthetic experiment; calibrated on 2026-08-23 | Model defaults; calibration record |
| $\alpha$ | Waveform amplitude | 0.4 | — | Model assumption | Model defaults |
| — | Simulated duration | 10.0 | s | Synthetic experiment | Model defaults |
| — | Time step | 0.01 | s | Model assumption | Model defaults |
| $P_{\mathrm{ref}}$ | Reference pressure | 60.0 | mmHg | Model assumption | Model defaults |
| $\eta$ | Blood viscosity | 3.5 × 10⁻³ | Pa·s | Order-of-magnitude choice for whole-blood viscosity (about 3–4 cP) | [24] gives the context of arterial blood flow; the value is not taken from it |
| $e$ | Stent effectiveness (default) | 0.85 | — | Model assumption, used only as a default | Model defaults |

The calibration of the baseline radius and the mean flow was made once, on 2026-08-23, by a parameter sweep. The sweep kept the equations unchanged and chose the values that gave plausible peak velocities at the narrowing. The numbers in this table are therefore illustrative and are not fitted to patient data. The table records the origin of every default, and the design records the choice.

## 5.2 Dataset generation

The dataset is generated offline from the physics model, by the procedure summarised in Fig. 5.1. Scenarios are sampled, simulated, windowed and labelled, and the cases are split into training, validation and test sets. The same simulator and windowing functions are later reused by the live monitor, so that the features seen by the classifier at run time are the features it was trained on.

![Fig. 5.1](../figures/stentguard-methodology.png)

*Fig. 5.1 Methodology: offline data and model build, and the live scenario to the dashboard.*

**Labels.** Each run is labelled with one of four synthetic severity classes, defined by the residual stenosis percentage of that run (Table 5.2). The boundaries are a labelling convention for the dataset and are not clinical grades. The open interval between 9 % and 10 % is not classified by the convention. A pre-stent stenosis is always sampled inside one class, but a post-stent residual is a continuous function of two sampled values and can fall into the gap. Such a draw is rejected and replaced by a new draw of the stent effectiveness, and the pre-stent value and every other parameter are left unchanged.

*Table 5.2 Synthetic severity classes (percent stenosis, inclusive ranges).*

| Class | Stenosis (%) |
|---|---|
| healthy | 0–9 |
| mild | 10–49 |
| moderate | 50–69 |
| severe | 70–99 |

**Sampling.** Standalone runs choose one of the four classes with equal probability, and then draw the stenosis uniformly inside that class. Stent pairs draw the pre-stent stenosis from the moderate or severe class only, because stenting a healthy or mild vessel is outside the scope of the dataset. The other parameters are drawn uniformly from the ranges in Table 5.3. Each draw uses a random generator seeded from the dataset seed and the index of the run, so that the same seed always gives the same runs.

*Table 5.3 Sampling ranges and fixed parameters.*

| Parameter | Range or value | Varied per run |
|---|---|---|
| Heart rate | 60–100 bpm | Yes |
| Mean flow | 1.5–2.5 mL/s | Yes |
| Waveform amplitude | 0.3–0.5 | Yes |
| Baseline radius | 1.8–2.2 mm | Yes |
| Stent effectiveness (pairs only) | 0.6–0.95 | Yes, for pairs |
| Viscosity | 3.5 × 10⁻³ Pa·s | No |
| Vessel and lesion lengths | 40 mm and 6 mm | No |
| Duration and time step | 10.0 s and 0.01 s | No |
| Reference pressure | 60 mmHg | No |

**Windowing.** Each trajectory is treated as follows. The first two cardiac cycles are discarded as warm-up. The remaining signal is cut into windows that each span two cycles, with a step of one cycle between successive windows. Both lengths are computed from the run's own heart rate, so that at 75 bpm, where the cycle lasts 0.8 s, the warm-up is 1.6 s, each window is 1.6 s long and successive windows start 0.8 s apart. Only complete windows are kept. A single 10 s run at 75 bpm therefore yields nine windows, and at the extremes of the sampling range the window length is between 1.2 s and 2.0 s. For each window, every signal is summarised by its mean and its population standard deviation, and the flow, pressure and pressure-drop signals are also summarised by a pulsatility index,

$$
\mathrm{PI} = \frac{\max x - \min x}{\overline{x}} \qquad (5.11)
$$

where $x$ is the signal over the window, $\overline{x}$ is its mean and PI is the pulsatility index. A zero mean makes the index undefined, and the code raises an error rather than return a value that is not finite.

**Dataset figures.** The medium dataset, generated with seed 20260823, contains 280 runs: 200 standalone runs and 40 pre- and post-stent pairs, which together make 80 runs. The runs belong to 240 cases, since a pair shares one case. The raw trajectories contain 280,280 rows, 1,001 for each run. Windowing produces 2,758 feature rows. The runs fall into the four classes as follows: healthy 69, mild 75, moderate 66 and severe 70. The case split is 167 for training, 37 for validation and 36 for testing, and the feature rows divide into 1,938, 433 and 387. The generation was repeated in memory as part of this report and reproduced the run, case and feature counts exactly (Appendix D).

**Leakage policy.** The ground-truth quantities are kept as metadata and never enter the feature matrix. These are the stenosis percentage, the total resistance, the effective radius and area, the stent effectiveness, the pre-stent stenosis and the stent state. The feature rows are assembled from an explicit list of columns, and a validation check verifies both that no leakage column is present and that the feature columns match the schema exactly, with no missing and no extra columns.

**Split.** The split unit is the case, not the run or the window, so a pre-stent run and its post-stent run always fall in the same split. Cases are grouped by their stratification class, which is taken from the pre-stent run of a pair or from the run itself for a standalone case. Within each class, the cases are shuffled with a seeded generator and allocated to the three splits by the largest-remainder method. The count assigned to split $k$ out of $K = 3$ for a class containing $n$ cases is

$$
c_k = \left\lfloor n f_k \right\rfloor + \mathbf{1}\!\left[k \in \mathcal{R}\right] \qquad (5.12)
$$

where $f_k$ is the requested fraction (0.70, 0.15 or 0.15), $\mathbf{1}[\cdot]$ is the indicator function, and $\mathcal{R}$ is the set of $n - \sum_j \lfloor n f_j \rfloor$ splits with the largest fractional parts of $n f_k$, with ties broken in the order train, validation, test. The method assigns every case to exactly one split and never leaves a split over- or under-full.

## 5.3 ML pipeline

The classifier is a Random Forest, chosen from three candidates. The task is to assign each feature window to one of the four classes. The 17 model features are listed in Table 5.4. They are grouped into statistics of flow, of pressure, of pressure drop, of velocity, and four known configuration values: the heart rate, the baseline radius, the mean flow and the waveform amplitude. The metadata columns, which include the window identifiers and times, are excluded from the model.

*Table 5.4 The 17 model features in five groups.*

| Group | Features |
|---|---|
| Flow statistics | flow mean, flow standard deviation, flow pulsatility index |
| Pressure statistics | pressure mean, pressure standard deviation, pressure pulsatility index |
| Pressure-drop statistics | pressure-drop mean, pressure-drop standard deviation, pressure-drop maximum |
| Velocity statistics | baseline velocity mean, stenosis velocity mean, stenosis velocity maximum, stenosis velocity standard deviation |
| Known configuration | heart rate, baseline radius, mean flow, waveform amplitude |

Three candidates were trained, each with hyperparameters fixed before any result was seen and never tuned against a result. Logistic regression is preceded by a standard scaler, with a fixed random state and an iteration limit of 1,000. The Random Forest has 300 trees, a fixed random state, all available processors, and balanced class weights. Gradient boosting uses the library defaults of 100 estimators, a learning rate of 0.1 and a maximum depth of 3, with a fixed random state. The selection metric is the macro-averaged F1 score over the $K = 4$ classes,

$$
F_1^{\mathrm{macro}} = \frac{1}{K}\sum_{c=1}^{K}\frac{2\,P_c\,R_c}{P_c + R_c} \qquad (5.13)
$$

where $P_c$ and $R_c$ are the precision and recall of class $c$. Macro-averaging gives each class the same weight, so the rarer classes count as much as the common ones.

The protocol has three stages, and the order is part of the design.

**Stage 1, selection.** All three candidates are trained on the training split and scored on the validation split only. The winner is the candidate with the highest macro-F1, with accuracy as the tie-break, and with the order in which the candidates are listed as the final tie-break,

$$
c^{*} = \arg\max_{c}\,\bigl(F_1^{\mathrm{macro}}(c),\ \mathrm{Acc}(c)\bigr) \qquad (5.14)
$$

where $\mathrm{Acc}$ is the accuracy and the maximum is taken lexicographically. The test split is not read at this stage. The reason is that choosing a model by its test score would make the test score an optimistic estimate of performance on new data.

**Stage 2, refit.** The winning configuration is refitted on the training and validation splits combined, with the same hyperparameters,

$$
f^{*} = \mathrm{fit}\bigl(c^{*},\ \mathcal{D}_{\mathrm{train}} \cup \mathcal{D}_{\mathrm{val}}\bigr) \qquad (5.15)
$$

where $f^{*}$ is the fitted model and $\mathcal{D}$ denotes a data split. The reason is that the validation split has then served its purpose, and the final model should use all the cases available for training.

**Stage 3, test.** The refitted model is evaluated once on the test split,

$$
M_{\mathrm{test}} = \mathrm{eval}\bigl(f^{*},\ \mathcal{D}_{\mathrm{test}}\bigr) \qquad (5.16)
$$

where $M_{\mathrm{test}}$ is the set of test metrics. Nothing is changed after this step. The reason is that a second look at the test split, after any adjustment, would reuse it for selection and make the reported figure optimistic.

The feature importances and the calibration curves were computed on the validation split only. The calibration figures were computed on the refitted model, which had seen the validation data during training. They are therefore in-sample and are not evidence of calibration on unseen data (Section 9.1). The confidence reported by the system is the forest's vote share for the predicted class, not a calibrated probability.

## 5.4 Healthy reference and comparison

Each monitored session runs two simulations of the same vessel. The first is the patient's own run, which is the post-stent run for a stented vessel. The second is the healthy reference. It has the same baseline radius, length, heart rate, duration, flow and reference pressure, and it is computed on the same time grid. It differs in exactly two respects: its stenosis is zero and it has no stent. The reference is constructed once for each session and is labelled as simulated wherever it is shown.

Because the two runs share the same flow waveform $Q(t)$ and the same reference pressure, the ratio of their pressure drops at any instant is

$$
\rho(t) = \frac{\Delta P_{\mathrm{p}}(t)}{\Delta P_{\mathrm{r}}(t)} \qquad (5.17)
$$

where $\rho(t)$ is the pressure-drop ratio, $\Delta P_{\mathrm{p}}$ is the patient's pressure drop and $\Delta P_{\mathrm{r}}$ is the reference's pressure drop. Substituting (5.7) for both runs and cancelling the common flow gives

$$
\rho = \frac{R_{\mathrm{total}}}{R_{\mathrm{base}}} = 1 + \frac{R_{\mathrm{extra}}}{R_{\mathrm{base}}} \qquad (5.18)
$$

where the reference has $R_{\mathrm{extra}} = 0$ and the same $R_{\mathrm{base}}$ as the patient. Equation (5.18) shows that $\rho$ is constant over a session and does not change with the cardiac cycle. For the default vessel, $\rho$ is 1.0 for no narrowing and rises with the lesion's resistance. It equals about 1.08 at 10 % residual narrowing and 3.25 at 50 %.

The status of the session is decided by $\rho$ against two thresholds, which were placed at the values the default vessel takes at the dataset's own 10 % and 50 % class boundaries. Table 5.5 gives the thresholds and the status bands.

*Table 5.5 Status thresholds on the pressure-drop ratio, with the corresponding stenosis for the default vessel and the corresponding classifier class.*

| Status band | Condition on $\rho$ | Default-vessel stenosis | Classifier classes that map to it |
|---|---|---|---|
| Within healthy range | $\rho \le 1.08$ | below about 10.1 % | healthy |
| Deviating | $1.08 < \rho \le 3.25$ | about 10.1 % to 50 % | mild |
| Significantly deviating | $\rho > 3.25$ | above 50 % | moderate, severe |

The thresholds are synthetic. They are the ratios that the default vessel takes at the dataset's own class boundaries, so for another geometry they would correspond to different percentages. They are not clinical thresholds. In particular, **$\rho$ is not fractional flow reserve.** FFR, defined in [3], is the ratio of mean distal pressure to aortic pressure, measured with a pressure wire during maximal hyperaemia, and compared with thresholds of 0.75 or 0.80 [3], [4]. The ratio $\rho$ is a ratio of two model pressure drops, computed at rest against a simulated healthy version of the same vessel. The two quantities must not be read as one another.

The dashboard leads with the pressure drop and the velocity at the narrowing, not the absolute inlet pressure, because the narrowing changes the first two and barely changes the third. The inlet pressure is the fixed 60 mmHg plus the drop. At the peak of the cycle the healthy drop is about 0.47 mmHg, and for Patient D, with 56 % residual narrowing, it is about 2.27 mmHg. Their inlet pressures differ by about 1.8 mmHg, or about 3 % of the reference, so a chart of absolute pressure would show two almost identical curves. The velocity at the narrowing, $v_{\mathrm{s}}$ from (5.9), is for Patient D about 5.2 times the healthy value, because the lumen area falls to about 19 % of the healthy area.

Fig. 5.2 shows a schematic of a narrowed vessel, with the lumen reduced over the length of the lesion. It is a drawing of the lesion's shape for visualisation and carries no simulated field of its own.

![Fig. 5.2](../figures/stentguard-vessel-flow-closeup.png)

*Fig. 5.2 Simulated vessel narrowing close-up (schematic).*

## 5.5 Continuous streaming

The simulator computes a complete trajectory in one algebraic pass when a session starts. The stream replays the cached trajectory over the WebSocket. Each frame takes the patient's and the reference's values at the same sample index, and carries the comparison, the trend and, when available, the classifier's output.

The stream is paced at 1:1 with wall-clock time, so one simulated second is played over one real second and the pulsation rate matches the scenario's heart rate. Elapsed time excludes any time spent paused. Frames are sent every 40 ms, which gives 25 frames per second; where two deadlines fall on the same 10 ms sample, the second frame is skipped.

After the first pass the stream does not end. It repeats the largest whole number of cardiac cycles that follow the two-cycle warm-up. For a 10 s run at 75 bpm, the warm-up ends at $t_0 = 1.6$ s, and the loop contains $N = 10$ cycles of $T = 0.8$ s, a length of $L = NT = 8.0$ s. The sample shown at elapsed time $\tau$ is

$$
t(\tau) = t_{\mathrm{idx}}(\tau') + \left\lfloor \frac{\tau - t_0}{L} \right\rfloor L, \qquad \tau' = \tau - \left\lfloor \frac{\tau - t_0}{L} \right\rfloor L \qquad (5.19)
$$

where $t(\tau)$ is the simulated time sent to the client, $t_{\mathrm{idx}}(\tau')$ is the time of the cached sample at the folded time $\tau'$, and $\lfloor\cdot\rfloor$ is the floor function. Equation (5.19) gives a time that increases without bound while the values repeat with the loop. The loop is continuous at its seam because every quantity is a function of the periodic flow waveform, so the sample after the last cycle equals the first sample of the loop.

The classifier is run again for each newly completed feature window. A window spans two cycles and a new window starts every cycle, so at 75 bpm a new window is completed every 0.8 s. Past the end of the cached trajectory, the window index keeps counting, and window $k$ is scored with the cached window whose index is $k$ modulo the number of cached windows. Every cached window spans whole cycles of the same periodic signal, so each carries the same features up to sample alignment. Scoring takes between about 130 and 220 ms, so it runs in a worker thread, and the frames carry the previous prediction until the new one is ready.

A session is stopped by a `stop` message, by the REST stop endpoint, or by a disconnection. A disconnection stops the session at once, and a monitored session stops its monitoring record at the same time. A reconnection to a session that has already been stopped is refused with code 4409. A cleanup timer of 30 s also runs after each connection ends, and it stops the session if no client has reconnected by then.

## 5.6 Progression model

The progression is a prescribed schedule. It changes the stent effectiveness from a starting value $e_0$ to a final value $e_1$ over a duration $T_p$, following either a linear or a sigmoid shape. The shape is defined on the normalised time $x = t/T_p$, with $x$ clamped to the range from 0 to 1,

$$
f(x) = \begin{cases} x & \text{linear} \\[4pt] \dfrac{\sigma\bigl(k(x - \tfrac12)\bigr) - \sigma\bigl(-\tfrac{k}{2}\bigr)}{\sigma\bigl(\tfrac{k}{2}\bigr) - \sigma\bigl(-\tfrac{k}{2}\bigr)} & \text{sigmoid} \end{cases} \qquad (5.20)
$$

where $\sigma(z) = 1/(1 + e^{-z})$ is the logistic function and $k = 10$ is the steepness of the sigmoid. The sigmoid is rescaled so that it runs exactly from 0 to 1 over the duration. The effectiveness prescribed at time $t$ is then

$$
e(t) = e_0 + (e_1 - e_0)\,f\!\left(\frac{t}{T_p}\right) \qquad (5.21)
$$

where $e(t)$ is the prescribed effectiveness. The stenosis that results from a stent of effectiveness $e$ on a lesion of $s_{\mathrm{lesion}}$ is given by (5.10), so the residual narrowing rises as $e$ falls.

The schedule is not applied directly. It is precomputed as a sequence of steps, one for each heartbeat. Each step is an ordinary simulation with its own effectiveness, and the stream switches from one step to the next at a beat boundary. The effectiveness of step $k+1$ is the largest of three values,

$$
e_{k+1} = \max\left\{\, e(t_{k+1}),\ \; e_k - \frac{\Delta_{\max}}{s_{\mathrm{lesion}}},\ \; e_1 \right\} \qquad (5.22)
$$

where $t_{k+1}$ is the switch time of the step, and $\Delta_{\max}$ is the largest allowed change in residual narrowing, 1 percentage point. The term $\Delta_{\max}/s_{\mathrm{lesion}}$ is the largest decrease in effectiveness that changes the residual narrowing by no more than $\Delta_{\max}$, because the residual is linear in $e$ with slope $s_{\mathrm{lesion}}$. The steps therefore follow the schedule and never change the narrowing by more than 1 percentage point at once. If the schedule were too steep to follow at that rate, the progression would take longer than requested rather than jump. Once the final value is reached, the last step is held for the rest of the session.

The switch points are the flow minima of the cycle. Flow is $Q(t)$ from (5.6), and its minimum within each cycle occurs where the sine is $-1$,

$$
t^{*} = \frac{3}{4}T, \qquad t_k = t^{*} + kT \qquad (5.23)
$$

where $t^{*}$ is the time of the first flow minimum and $t_k$ is the $k$-th switch time. At 75 bpm, $t^{*} = 0.6$ s. The switch is made here because the pressure drop and the velocity at the narrowing are proportional to flow, so the change of step adds the smallest jump at the flow minimum. On the demonstration patient, sampled at the stream's 25 Hz, the largest jump at a switch was 0.041 mmHg in pressure drop, against 0.276 mmHg for the largest jump within one beat. For the velocity at the narrowing the figures were 0.019 m/s and 0.123 m/s. Each switch jump is therefore about 15 % of the in-beat jump. The jump at a switch is therefore small, and the test suite checks that it never exceeds the largest jump within a beat.

The demonstration patient, Patient E, has a stent of starting effectiveness 0.90 on an 80 % lesion, with a final effectiveness of 0.25 reached over 120 s on the sigmoid shape. The residual narrowing therefore rises from $80(1 - 0.90) = 8$ % to $80(1 - 0.25) = 60$ %. The plan for this progression has 152 steps. The largest change in residual narrowing between consecutive steps is about 0.88 percentage points, which is below the limit.

The trend estimate describes the recent behaviour of the ratio $\rho$ from (5.17). It uses the last 10 simulated seconds. Its rate is the difference between the newest and the oldest value in that window, divided by the time between them,

$$
r = \frac{\rho_n - \rho_m}{t_n - t_m} \qquad (5.24)
$$

where $\rho_n$ and $\rho_m$ are the newest and oldest values in the window, and $t_n - t_m$ is the window length, which is at most 10 s. No rate is reported until at least 0.8 s of history exists, which is one beat at 75 bpm. When the ratio is rising and below the next threshold $\theta$ above it, the time that a straight line at the current rate would take to reach $\theta$ is

$$
\tau_\theta = \frac{\theta - \rho_n}{r} \qquad (5.25)
$$

where $\tau_\theta$ is a linear extrapolation in seconds. It is a straight-line estimate, not a prediction. It is undefined when the ratio is stable or falling, or when it is already above every threshold.

The direction of the trend has hysteresis, so that a rate hovering at a boundary does not change the label at every frame. Let $D_n$ be the direction at the current frame. Then

$$
D_n = \begin{cases} \text{rising} & \text{if } r > 0.001 \text{ or } (D_{n-1} = \text{rising} \text{ and } r > 0.0005) \\ \text{falling} & \text{if } r < -0.001 \text{ or } (D_{n-1} = \text{falling} \text{ and } r < -0.0005) \\ \text{stable} & \text{otherwise} \end{cases} \qquad (5.26)
$$

The rate must exceed 0.001 per second to leave the stable state, and it must fall below 0.0005 per second to return to it. The rates are in units of the ratio per simulated second.

The trend produces one kind of warning. When the time $\tau_\theta$ for the next threshold first falls below 30 s, a `trend_warning` event is recorded, and it is recorded at most once for each threshold in a session. The warning is a statement about the last 10 s of the simulated trajectory. It carries no information about the schedule and has no validated predictive value.

Table 5.6 collects the constants that govern the progression, the trend and the stream.

*Table 5.6 Progression, trend and streaming constants.*

| Constant | Value | Role |
|---|---|---|
| Steepness of the sigmoid, $k$ | 10 | Shape of the sigmoid schedule (5.20) |
| Largest change in residual narrowing per step, $\Delta_{\max}$ | 1 percentage point | Step limit (5.22) |
| Trend window | 10 s | Span used for the rate (5.24) |
| Minimum history before a rate is reported | 0.8 s | One beat at 75 bpm |
| Rate to leave the stable state | 0.001 per s | Hysteresis (5.26) |
| Rate to return to the stable state | 0.0005 per s | Hysteresis (5.26) |
| Trend warning | time to next threshold below 30 s | `trend_warning` event |
| Frame rate | 25 Hz (one frame every 40 ms) | Stream pacing (Section 5.5) |
| Loop length | 10 cycles, 8.0 s, from $t = 1.6$ s | Continuous replay (5.19) |

The time scale of the progression is compressed. The demonstration covers 120 s, whereas in-stent restenosis develops over months after the procedure [5], [6]. As an illustration only, if the process took three months, which is about $7.8 \times 10^{6}$ s, the demonstration would run about 65,000 times faster than the process it represents. The schedule is therefore a device for showing the status changes and the trend on screen, and it does not describe the biology, the rate or the timing of restenosis in a patient.

## 5.7 Blood-flow visualisation

The vessel view can show the blood flow as moving particles inside the lumen. The particles are a picture of the flow the model already computes, so the drawing must not show a speed that the model does not have. The model is zero-dimensional and has no velocity field, so the only speed it defines is the mean speed of a cross-section. Under conservation of mass, a flow $Q$ passing through a section of lumen radius $r$ has a mean speed

$$
v = \frac{Q}{\pi r^{2}} \qquad (5.27)
$$

where $v$ is the mean cross-section speed (m/s), $Q$ is the flow (m³/s) and $r$ is the local lumen radius (m). Equation (5.27) is the continuity relation of Equation (5.9) written for any section along the vessel, not only the healthy one and the narrowing. The display converts the units to millilitres per second and millimetres, so that $v$ is shown in millimetres per second.

The particles are placed along the vessel length. A particle at fraction $s$ of the length moves forward at a speed set by the mean speed at that section, with the time scale of the animation,

$$
\frac{\mathrm{d}s}{\mathrm{d}t} = \frac{v(s)}{\kappa\,L} \qquad (5.28)
$$

where $s$ is the fraction of the vessel length (from 0 to 1), $L$ is the vessel length (m), and $\kappa = 10$ is the time factor of the animation. The factor slows the animation by ten times relative to simulated time, for both vessels at once, so that the healthy vessel and the stented vessel move at the same relative rate and can be compared. The particles are counted at 160 per vessel, a fixed number, so the work per frame does not grow with the run.

The speed depends only on the section. Each particle also has a lateral position across the lumen, kept inside the wall at no more than 0.8 of the local radius, and the lateral position does not change its speed. The drawing therefore shows one mean speed for each section, not a parabolic or any other velocity profile. The particles are shaded brighter where the mean speed is higher, and the shading is a secondary cue. This is the honest reading of a zero-dimensional model: it gives a speed for each section and says nothing about how the speed varies across the lumen or in time within one beat.

The consequence for the narrowing is direct. Patient D has a lumen area of 19.4 % of the healthy area (Section 8.2), so at the same flow the mean speed at the narrowing is about 5.2 times the healthy value. In the animation the particles pass the narrowing about five times faster than the healthy vessel. The particles are not blood cells, and the animation has no physical meaning beyond the mean speed in equation (5.27).

Fig. 5.3 shows the view for Patient D, with the stented vessel above the healthy reference, both drawn at one shared scale. The particles in the narrowing move faster than those in the healthy vessel, as equation (5.27) requires, and the caption under each vessel gives the rule that was used.

![Fig. 5.3](../figures/fig_blood_flow_patient_d.png)

*Fig. 5.3 Blood-flow view of Patient D, 16 October 2026: stented vessel with 56 % narrowing (above) and healthy reference (below), schematic and not to scale. The flow animation is slowed ten times for visibility; speed = flow ÷ local area (equation 5.27).*

## 5.8 Alarm logic

The ward raises alarms from the comparison status of each of its seven patients. The rules are fixed and are written in the header of the alarm engine, so that a reader can check them against the code. There are two levels. A **warning** is raised for the deviating status. A **critical** alarm is raised for the significantly deviating status. Nothing is raised for the within-healthy-range status. The engine holds at most one active alarm for each patient.

The engine decides each change from the previous status of the patient and the new one. Table 5.7 gives the transitions. The alarm is recorded in the events table at each change, with its level, its cause and its time, and the alarm is shown in the ward until it is cleared.

*Table 5.7 Alarm transitions of the ward engine.*

| Change of status | Action on the alarm | Clear reason recorded | Cause recorded on a new alarm | Sound |
|---|---|---|---|---|
| Ward start, patient already deviating | Raise a warning | — | "Deviating at ward start" | One chime |
| Ward start, patient already significantly deviating | Raise a critical alarm | — | "Significantly deviating at ward start" | Urgent tone until acknowledged |
| Within healthy range to deviating | Raise a warning | — | "from within healthy range to deviating" | One chime |
| Deviating to significantly deviating | Clear the warning, raise a critical alarm | escalated | "from deviating to significantly deviating" | Urgent tone until acknowledged |
| Significantly deviating to deviating | Clear the critical alarm, raise a warning for the remaining condition | improved | "from significantly deviating to deviating" | One chime |
| Deviating or significantly deviating to within healthy range | Clear the alarm | returned to healthy range | — | None |
| Any state, ward stopped | Clear every alarm | ward stopped | — | None |
| Any active alarm, user acknowledges | Mark acknowledged; it stays on screen while its condition lasts | — | — | The sound for this alarm stops |

Three rules make the table safe to read at a glance.

1. **A worsening is always a new alarm.** When a warning becomes critical, the warning is cleared as escalated and a new critical alarm is raised, even if the warning had been acknowledged. Its new identifier means that the sound plays again, so a user who acknowledged the warning is not left without a sound for the more serious condition.
2. **An acknowledgement only stops the sound.** An acknowledged alarm stays in the alarm bar and on the tile for as long as the condition lasts. It is removed only when the condition clears, so a user cannot make a deviating patient disappear from the ward by acknowledging it.
3. **The ward start states the situation.** A patient that is already outside the healthy range when the ward starts is not reported as a change. Its alarm carries the words "at ward start", so the event history says that the alarm was found, not that the patient changed.

The silence control is not part of the engine. It is in the browser, and it mutes sound for two minutes, with a visible countdown, so that a user can stop the tone while the alarms stay on screen (Section 4.6.9). It records no event, because the backend does not know it has happened. Acknowledgement is the only user action that is recorded in the events table.

The thresholds are the same as the single-patient status thresholds of Section 5.4. An alarm therefore says that the simulated comparison has left the healthy range, and it has the same limits as that comparison. The alarms are simulated and are not a clinical alarm system.
