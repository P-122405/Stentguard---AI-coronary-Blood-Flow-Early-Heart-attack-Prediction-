# Viva preparation

Answers are in plain spoken English, with the numbers the report uses. The last three sections cover the hard questions, the demo recovery steps and a one-page list of numbers.

## Project overview

**Q1. What is StentGuard?**
StentGuard is a non-clinical research prototype. It simulates blood flow through one coronary artery segment, with and without a stent, and shows the result on a live dashboard next to a healthy reference. It is a teaching and research tool, not a medical device.

**Q2. What problem does it address?**
Full computational fluid dynamics shows how narrowing changes flow, but it is slow and hard to inspect. StentGuard uses a simple, fast, inspectable model, so a user can see how a narrowing or a stent changes pressure, flow and velocity in real time.

**Q3. What did you build?**
A physics model of one vessel segment, a synthetic dataset generator, a Random Forest classifier with a fixed selection protocol, a patient-linked monitor with a healthy reference, a simulated stent progression, and a React dashboard served by a FastAPI backend.

**Q4. What is the headline result?**
On the held-out test split, the classifier reaches an accuracy of 0.9225 and a macro-F1 of 0.9242 over 387 feature windows. The live demonstration moves one patient from within the healthy range to significantly deviating, with status changes at 24.65 s and 77.40 s.

**Q5. How big is the software?**
The automated tests number 1,738 for the Python code (backend, simulation, machine learning, integration and scaffold), and 466 for the frontend in 34 test files. All of them pass, and the frontend type check and production build are clean.

**Q6. How do you run it?**
One command: `start.bat` on Windows, or `./start.sh` on Linux and macOS. The first run installs the packages, builds the frontend, generates the dataset, trains the model and seeds the demonstration patients, and it takes about 5 min 35 s. Later runs take about 6 s.

## Physics model

**Q7. What is the physics model?**
A zero-dimensional, algebraic model of one straight vessel segment. Narrowing raises the resistance of the segment, and pressure drop equals flow times total resistance. It is a lumped model, so it has no spatial flow field.

**Q8. Why Hagen–Poiseuille?**
Hagen–Poiseuille gives the resistance of a straight tube from its radius, length and viscosity. The segment's resistance is 8ηL/(πr0⁴), and the lesion adds a further resistance that depends on its effective radius. It is standard, easy to test, and enough to show how narrowing changes pressure drop.

**Q9. What are the default geometry values?**
The baseline vessel radius is 2.0 mm and its length is 40 mm. The lesion is 6 mm long at 80 % severity. The heart rate is 75 bpm, the outlet pressure is 60 mmHg, and the blood viscosity is 3.5 × 10⁻³ Pa·s.

**Q10. How is the stent represented?**
As a single parameter. The residual narrowing equals the pre-stent narrowing multiplied by one minus the stent's effectiveness, and the result runs through the same simulator. There is no strut geometry, deployment or tissue response.

**Q11. Why is the flow waveform a sinusoid?**
It is a single-harmonic sinusoidal waveform. That is a deliberate simplification: the goal is a periodic pulsatile flow with a known mean and amplitude, not a physiological waveform. It is one of the scope limits the report states.

**Q12. What does the model get wrong?**
It has no spatial flow field, no turbulence, a rigid wall and a fixed outlet pressure, and it is not fitted to any patient. The parameters are order-of-magnitude choices, which the report says explicitly.

## Dataset and leakage

**Q13. How was the dataset made?**
With seeded parameter sweeps of the physics model. The medium dataset uses seed 20260823 and gives 280 simulation runs, which produce 2,758 feature windows. There are 240 unique cases.

**Q14. What features does the classifier use?**
Seventeen features, summarising flow, pressure, pressure drop and velocity in each window, plus the heart rate, the baseline radius, the mean flow and the waveform amplitude. The bookkeeping columns, such as run and window identifiers, are not features.

**Q15. How are the four classes defined?**
By the residual narrowing: healthy is 0 to 9 %, mild 10 to 49 %, moderate 50 to 69 % and severe 70 to 99 %. The class counts are 69 healthy, 75 mild, 66 moderate and 70 severe runs.

**Q16. How is data leakage prevented?**
The ground-truth columns, such as stenosis percentage, effective radius, total resistance and stent fields, are kept as metadata only. A check raises an error if any of them reaches the feature matrix, and the split is made by case, not by window.

**Q17. Why split by case rather than by window?**
Overlapping windows from one run, and a pre-stent and post-stent pair from one case, are highly correlated. If they fell on both sides of a split, the test would be optimistic. Splitting by case keeps every related row on one side.

**Q18. What are the split sizes?**
Cases are split 167 for training, 37 for validation and 36 for test. The windows are 1,938, 433 and 387. Dataset regeneration reproduces the same counts, which the report records.

## ML model and evaluation

**Q19. Why a Random Forest?**
Three candidates were trained with fixed hyperparameters: logistic regression, a Random Forest and gradient boosting. The Random Forest had the highest validation macro-F1, 0.860, against 0.854 for gradient boosting and 0.573 for logistic regression. Macro-F1 was declared as the selection measure in advance.

**Q20. How was the model selected?**
On the validation split alone. The winner was refitted on training and validation together, then evaluated exactly once on the test split. The test split was not used to choose anything.

**Q21. What do the test results show?**
An accuracy of 0.9225 and a macro-F1 of 0.9242 over 387 windows. The moderate and severe classes were classified without error, and all 30 misclassified windows are confusions between healthy and mild.

**Q22. Why is logistic regression so much worse?**
Its validation macro-F1 is 0.573, against about 0.86 for both tree ensembles. That suggests the relationship between the features and the classes is not linear. Resistance scales with the inverse fourth power of the radius, which a linear model cannot follow.

**Q23. What does the confidence number mean?**
It is the average, over the 300 trees of the forest, of each tree's probability for the predicted class. It measures how strongly the forest agrees, not the probability that the state is correct. The report calls it uncalibrated.

**Q24. Are the calibration figures trustworthy?**
Not fully. The stored Brier scores and reliability curves score the served model against the validation split, which the model was trained on, so they are optimistic. The report says so, and it says the test split was deliberately not reused.

**Q25. Where does the classifier struggle?**
At the healthy and mild boundary. On the test split, 21 of 96 healthy windows were predicted as mild, and 9 of 104 mild windows were predicted as healthy. A 12 % residual narrowing, for example, sits just above the 10 % cut-off.

## Healthy reference and comparison

**Q26. What is the healthy reference?**
A simulated copy of the same vessel, with the stenosis set to zero and the stent removed. It runs through the same simulator, on the same time grid, so each frame compares the patient and the reference at the same instant.

**Q27. How is the comparison status decided?**
By the pressure-drop ratio, which is the patient's pressure drop divided by the reference's. A ratio up to 1.08 is within the healthy range, up to 3.25 is deviating, and above 3.25 is significantly deviating. These thresholds are synthetic and not clinical.

**Q28. Why compare pressure drop rather than absolute pressure?**
Absolute pressure barely changes, because the inlet pressure is the outlet pressure plus the drop, and the outlet is fixed at 60 mmHg. The healthy drop peaks at about 0.47 mmHg, so the drop and its ratio are what show the narrowing.

**Q29. Why does the healthy reference never show narrowing?**
By definition it is the same vessel with no lesion and no stent. Its pressure-drop ratio is 1.00 everywhere, so the reference is a baseline, not a second patient.

**Q30. What do the demonstration patients show?**
Patient A is a well-deployed stent with a ratio of 1.03. Patient B has 12 % residual narrowing and a ratio of 1.10. Patient C reaches 1.55, and Patient D, a failed stent with 56 % residual narrowing, reaches 4.85.

**Q31. What is the ratio for Patient B's boundary case?**
The physics status is deviating, because 1.10 is above 1.08. The classifier says healthy at 0.68 confidence. The two methods disagree, and the interface shows both results and labels the disagreement.

## Continuous monitoring and progression

**Q32. What does continuous monitoring mean here?**
The stream sends frames at about 25 per second, paced one to one with simulated time, and runs until the user stops it. The measured rate was 24.7 and 24.8 frames per second in two runs of about 30 s each.

**Q33. What is the progression?**
A prescribed schedule in which the stent's effectiveness falls from 0.90 to 0.25 over 120 s on a sigmoid curve. Residual narrowing rises from 8 % to 60 %. It is precomputed as 152 steps, one per heartbeat, and no step changes the narrowing by more than one percentage point.

**Q34. What happened in the demonstration run?**
Patient E starts within the healthy range, with a ratio of 1.063 at 10 s. It becomes deviating at 24.65 s, when its ratio passes 1.08, and significantly deviating at 77.40 s, when its ratio passes 3.25. At 120 s the narrowing is 60 % and the ratio is 6.706.

**Q35. What is the trend estimate?**
The slope of the pressure-drop ratio over the last 10 simulated seconds, and the time a straight line at that slope would take to reach the next threshold. It is arithmetic, not a forecast. The warning at 20.6 s said 6 s to the 1.08 threshold, and the crossing came at 24.65 s.

**Q36. Did the trend warnings predict well?**
Not precisely. Both examples predicted the crossing later than it happened: the 20.6 s warning predicted about 26.6 s against an actual 24.65 s, and the 63.8 s warning predicted about 91.8 s against an actual 77.40 s. A straight line does not follow a curve that is still steepening.

**Q37. Why do the progression steps switch at heartbeat boundaries?**
Each step is a steady periodic waveform, so switching in the middle of a beat would splice two waveforms at an arbitrary point. Switching at the flow minimum keeps the shape. The largest jump at a switch is about 15 % of the largest frame-to-frame jump inside one heartbeat, and a test checks that it never exceeds that.

**Q38. What does the monitor show when the status changes?**
A banner at the top of the monitor, with a single border for deviating and a double border for significantly deviating, and an entry in the events list. The banner gives the time to two decimals, for example 24.65 s and 77.40 s.

## System design and implementation

**Q39. What is the architecture?**
Five layers: the simulation, the dataset, the machine learning, the backend and the frontend. Each package depends only on the packages below it. The simulation has no HTTP code, the backend orchestrates, and the frontend contains no physics.

**Q40. How do the frontend and backend talk?**
REST for setup and queries, and one WebSocket for the live stream. The client sends pause, resume and stop messages over the same socket. The frame carries the patient's readings, the healthy reference, the progression and the trend.

**Q41. Where is the data stored?**
In a SQLite file, with nine tables for patients, procedures, vessels, lesions, stents, monitoring sessions, measurements, predictions and events. Simulation sessions, the loaded model and the live stream state are held in memory.

**Q42. How does the single command start the application?**
The launcher creates a virtual environment, installs the pinned packages from the lock file, builds the frontend if the build is missing or stale, trains the model only if it is missing, seeds the seven demonstration patients, starts the backend and opens the browser. It does not modify tracked files.

**Q43. Why does the backend serve the frontend?**
So the application runs on one port with one address. The production build is served from the same origin, so there are no cross-origin settings to get wrong, and a page refresh on any path returns the dashboard rather than a 404.

**Q44. What did you choose not to use?**
A charting library, a state-management library, a relational database for the simulation surfaces, and containers. Each was a deliberate scope decision recorded in the report, to keep the system small and inspectable.

**Q45. Which parts are original and which come from libraries?**
The physics model, the dataset generator and its leakage checks, the selection protocol, the comparison, the progression schedule, the trend estimator, the monitoring session logic and the dashboard are original. FastAPI, scikit-learn, React and the other libraries provide the infrastructure and the standard learning algorithms.

## Testing

**Q46. How is the software tested?**
In layers: simulation, dataset, machine learning, backend, integration and frontend. There are 1,738 Python tests in the backend, simulation and machine-learning code, and 400 frontend tests in 27 files. All pass.

**Q47. What do the tests check?**
Behaviour the design states: for example that the dataset split never puts related runs in different splits, that the leakage check raises an error, that the 405 and 404 responses are unchanged, and that the progression step never exceeds one percentage point.

**Q48. Do the tests prove the physics is right?**
No. They prove the code does what the design says. Whether the design matches biology is a separate question, and the report makes no claim about accuracy in patients.

**Q49. How did you check the equations?**
The Chapter 5 equations were checked against the code, with 76 checks passing and none failing, and the dataset was regenerated to match the recorded manifest.

**Q50. How was the clean first run verified?**
A fresh clone was made in a temporary folder and the launcher was run. After the fix, git status in that clone showed nothing modified. An earlier first run, before the fix, took 5 min 35 s, and a second run in the same copy took about 6 s.

**Q51. What did the tests miss?**
Browser-side behaviour: the tab-close check was run against the server with a WebSocket client, because the browser tab froze during testing. Linux and macOS launch paths were checked for syntax only.

## Limitations

**Q52. What is the biggest limitation?**
The data is entirely synthetic. The test accuracy measures agreement with the simulator's labels, not with flow states measured in patients.

**Q53. Is the model just learning the simulator?**
In large part, yes. The labels come from thresholds set in the simulator, so the classifier can only learn what the simulator encodes. That is the reason the report says the metrics measure agreement with the simulator and nothing more.

**Q54. What about the single split?**
There is one train, validation and test split, and the test split was evaluated once. That gives one test number with no variance, and a different split could give a different number. With 36 test cases, one case changes the result noticeably.

**Q55. Is the session store durable?**
No. Sessions and the loaded model live in process memory, so a backend restart loses every active session. A stored monitoring record can remain without its live session, and the interface reports it as stale.

**Q56. Is there any security?**
No authentication, no authorisation and no rate limit. Any client that can reach the port can read the data and start or stop a session. The application is meant to run on one machine, bound to 127.0.0.1.

**Q57. Can the progression be trusted for timing?**
No. The time scale is compressed by design, so the simulated seconds correspond to no real interval. A real in-stent restenosis develops over months, and the schedule only demonstrates a status change.

## Future work

**Q58. What would you do next for the physics?**
Add the Windkessel compliance element and the Young–Tsai stenosis loss, which the design draft proposes. Each would change the output, so each would need its own validation.

**Q59. What would you do next for the machine learning?**
Use repeated cross-validation over cases to get a spread of scores, and a separate held-out calibration set so calibration can be measured out of sample. The pressure-ratio regression task from the design draft is a further option.

**Q60. What would make it usable beyond a demonstration?**
A persistent session store, authentication and authorisation, so the system can run beyond one machine and survive restarts.

**Q61. How would you validate it against real data?**
Obtain de-identified measured pressure, flow or velocity data for the same geometry, compare the physics model against it, and then test the classifier on labelled patient data. That work needs ethics approval and clinical input, and it has not been done.

**Q62. What is the next step after validation?**
Only then would any clinical claim be considered. Until validation is done, the outputs remain a research and teaching simulation.

## Hard questions

**H1. Why is synthetic data meaningful at all?**
It is meaningful for what the project claims, which is that the classifier separates flow states the simulator can produce, and that the monitor reports changes correctly. It is not meaningful as evidence about patients. The project does not claim otherwise: every metric is stated as agreement with the simulator, and the real-data validation is listed as the next step.

**H2. Did the model just learn the simulator?**
In large part, yes, and that is the honest answer. The labels are thresholds on the simulator's own narrowing, so a classifier that reproduces those labels is reproducing the simulator. What the project can show is that the classifier does this with 0.9225 accuracy on cases it never saw during training, and that it fails in the expected place, the healthy and mild boundary.

**H3. If the accuracy is 0.9225, why is the model not clinically useful?**
Because accuracy is measured against synthetic labels, not against clinical outcomes. A high score on the simulator says the classifier is consistent with the simulator, not that it would be right for a patient. The model also has no calibrated confidence, and its errors sit on the boundary that matters most clinically.

**H4. Why is the stented case misclassified?**
Patient B has 12 % residual narrowing, which is just above the 10 % healthy and mild cut-off. The physics comparison correctly says deviating, with a ratio of 1.10 against a threshold of 1.08, while the classifier says healthy with 0.68 confidence. The two methods disagree near their boundary, and the interface shows both results rather than hiding the disagreement.

**H5. Why is the pressure-drop ratio not FFR?**
Fractional flow reserve is measured in a patient, during hyperaemia, as a ratio of distal to aortic pressure. The ratio in StentGuard is a ratio of two simulated pressure drops, one for the patient and one for the healthy reference, at rest. The two share a concept but not a measurement, so the report says the ratio is not FFR and does not use the clinical thresholds.

**H6. Why is the progression time-compressed?**
Real in-stent restenosis takes months, and a live demonstration needs a change in about two minutes. Compressing the time keeps the status change visible while the audience watches. The cost is that the timing says nothing about the real disease, and the report states that the time scale is arbitrary.

**H7. Why not use CFD?**
CFD would give a spatial flow field, which this project does not need for its question. The question is whether a classifier can recognise flow states from pressure and flow signals, and that needs 280 runs to build the dataset and a live stream of every frame. A three-dimensional simulation for each run and each live stream would be far heavier to build and inspect, which is why the report uses the lumped model.

**H8. Why no cross-validation?**
Cross-validation was not part of the pre-declared protocol, which fixed one split and one test evaluation to avoid choosing the model using the test data. The cost is that the test result has no spread. The report lists repeated cross-validation over cases as future work, and it says the single test number should be read with that in mind.

**H9. What happens if the server restarts?**
Every active monitoring session and the loaded model in memory are lost. A monitoring record stays in the database, and the interface reports it as stale. The operator starts the monitor again, and the stream restarts from the beginning. Persistence was left out of the minimum viable scope, and it is the first item in the future work.

**H10. Why is there no authentication?**
The application is designed to run on one machine, bound to the loopback address, for a single user. Authentication would add a login system that a single-user demonstration does not need. That is a deliberate scope limit, and it means the application must not be run on a shared or networked machine.

**H11. What did you build versus what came from libraries?**
I built the physics model, the dataset generator and its leakage checks, the model selection protocol, the healthy reference and comparison, the progression schedule, the trend estimator, the monitoring session logic and the dashboard. The Random Forest, gradient boosting, logistic regression, FastAPI, React and the test frameworks come from libraries.

**H12. How would you validate it against real data?**
I would obtain de-identified measured pressure, flow or velocity data for the same kind of vessel, and compare the physics model against it before anything else. Then I would test the classifier on labelled patient data, under ethics approval and with clinical input. Until that is done, the project makes no clinical claim.

**H13. Why does a warning chime once but a critical tone repeat?**
A warning is a change the user should notice once. A critical alarm is a condition that stays dangerous until someone responds, so its tone repeats until it is acknowledged. "Silence all for 2 minutes" mutes sound for a fixed time and leaves the alarm on screen, so a silence can never hide an alarm.

**H14. Would this ward be safe in a real ward?**
No, and the project says so on screen and in the limitations. The alarms are threshold rules on synthetic patients, with no hysteresis, delay or persistence filter, and no clinical validation. A real alarm system needs that validation, a design that avoids alarm fatigue, and regulatory review, none of which this prototype has.

**H15. How do you know the ward keeps up with seven patients?**
I measured it, twice before the batching change and twice after, for 120 s each with seven patients and a ward viewer connected. Before batching the server used 107% to 121% of one core. After batching it used 43% to 66%. In the batched runs every window of every patient was scored, one about every 0.8 s, and the longest gap between predictions was 1.2 s. The two runs before batching do not agree on skipped windows: one run skipped about a third of them and the other skipped none, so the skipping depends on the load on the machine. Section 8.4.3 gives all four runs and Section 9.1 gives the limit: seven patients were measured, and no larger ward was.

## Demo failure recovery

Run these from the repository root, in PowerShell. Keep the browser open on the dashboard at http://127.0.0.1:8000 before the audience arrives.

**The backend will not start.**
Say: "The backend is restarting, the simulation is unaffected by the browser."
Do:
1. Check whether something already holds port 8000: `netstat -ano | findstr :8000`. If a process ID appears, close the "StentGuard backend" window, or stop that process with `taskkill /PID <id> /F`.
2. Start the backend by hand: `.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`.
3. Check it answers: `curl http://127.0.0.1:8000/health`. The reply should report status ok and the model loaded.
4. If `.venv` is missing, run `start.bat` again and wait for it to finish.

**The browser freezes.**
Say: "The browser has stalled. The backend is still running, so I'll open a fresh tab."
Do:
1. Open a new tab at http://127.0.0.1:8000.
2. If the old tab will not close, open Chrome's Task Manager with Shift+Esc and end that tab's process. The backend is not affected.
3. In the new tab, choose Patient E and click Start Monitoring. The stream starts again from 00:00.

**The model fails to load.**
Say: "The classifier is not loading. I'll show the rest of the monitor while I fix it."
Do:
1. Check the model file exists: `dir models\random_forest_v1\model.joblib`.
2. Check the backend sees it: `curl http://127.0.0.1:8000/ml/models`.
3. If the file is missing, regenerate it. This takes a few minutes, so do it before the demo, not during it:
   `.venv\Scripts\python.exe -m scripts.generate_dataset --size medium --seed 20260823 --write --no-experiment-record`
   `.venv\Scripts\python.exe -m scripts.train_baseline --no-experiment-record`
   Training writes a new model, so delete any partial `models\random_forest_v1` folder first.
4. If the model still does not load, carry on without the ML panel. The physics comparison and the status banners do not depend on the classifier.

**The WebSocket drops mid-demo.**
Say: "The live stream has dropped. That ends the session on the server, so I'll start it again."
Do:
1. Check the backend is still up: `curl http://127.0.0.1:8000/health`.
2. If it is up, click the Patient E card again and press Start Monitoring. Patient E restarts from 00:00, so say so before you start again.
3. If the backend has stopped, restart it as above. Every session was in memory, so all sessions are lost.
4. If the live stream cannot be recovered, show the recorded screenshots of the two banners in the report, Figures 8.7 and 8.8, and explain what they show.

## Numbers to remember

- Simulation runs: 280, giving 2,758 feature windows and 240 unique cases.
- Case split: 167 training, 37 validation, 36 test. Window split: 1,938, 433, 387.
- Features: 17. Classes: 4 (healthy, mild, moderate, severe).
- Random Forest validation macro-F1: 0.860. Gradient boosting: 0.854. Logistic regression: 0.573.
- Test accuracy 0.9225, macro-F1 0.9242, over 387 windows.
- Healthy/mild errors on test: 21 of 96 healthy predicted as mild, 9 of 104 mild predicted as healthy.
- Random Forest trees: 300.
- Vessel radius 2.0 mm, length 40 mm, lesion 6 mm at 80 % severity, heart rate 75 bpm, outlet 60 mmHg.
- Healthy drop peak about 0.47 mmHg; failing stent 56 % residual narrowing gives about 2.27 mmHg.
- Thresholds on the pressure-drop ratio: 1.08 (healthy limit) and 3.25 (deviating limit). Synthetic.
- Patient A ratio 1.03; Patient B 12 % residual, ratio 1.10; Patient C 1.55; Patient D 56 %, ratio 4.85.
- Patient E: stent effectiveness 0.90 to 0.25 over 120 s, sigmoid. Residual narrowing 8 % to 60 %.
- Patient E: ratio 1.063 at 10 s and 6.706 at 120 s.
- Patient E status changes: deviating at 24.65 s; significantly deviating at 77.40 s.
- Trend warnings: 20.6 s (6 s to 1.08); 63.8 s (28 s to 3.25).
- Progression: 152 steps, each at most one percentage point.
- Stream rate: about 25 frames per second, paced to simulated time. Measured 24.7 and 24.8 per second.
- Simulator call: 1.4 to 2.1 ms for a 10 s trajectory.
- Python tests: 1,738 across six folders (simulation 171, datasets 387, ML 304, backend 824, integration 50, scaffold 2). Frontend tests: 466 in 34 files.
- Ward, seven patients: 120 s runs, two before and two after batching. CPU 107-121% of one core before, 43-66% after; every window scored after batching, longest gap 1.2 s. Alarm timeline in Table 8.7 (16 October 2026 run).
- First run: 5 min 35 s (measured before the fix). Second run: about 6 s.
- Python 3.11 or newer; Node.js 24 for the frontend.
- Database: SQLite, nine tables.
- Port 8000 serves the dashboard, the API and the documentation at /docs.
