# 08 · Viva questions

Forty questions with model answers, then a 15-question self-quiz with answers. Each answer points to the chapter where the detail lives. Answers are short on purpose: in a viva, say the short version first, then offer to go deeper.

## Part A: the project in general

**1. What is StentGuard?**
A research prototype: a simulated ward monitor for stented coronary arteries. It simulates patients, compares each with a healthy reference of the same vessel, raises alarms from explicit rules, and shows a machine-learning assessment beside the physics. Everything is synthetic. (`00_START_HERE.md`)

**2. Does it treat or diagnose anyone?**
No. It is a research simulation. The app says so on every screen ("Not a medical device"). The thresholds and the classifier are synthetic and not clinically validated. (`00_START_HERE.md`; `05_FRONTEND_TOUR.md`)

**3. Where does the patient data come from?**
Seven demo patients, A to G, seeded by `scripts/seed_demo_patients.py`. Each is a simulated vessel with an 80% lesion and one stent. No real patient data is used or present.

**4. What are the main parts of the system?**
The physics simulator (`simulation/`), the FastAPI backend (`backend/`), the classifier (`ml/`), the dataset generator (`datasets/`), and the React frontend (`frontend/`). (`00_START_HERE.md`)

**5. Why is the backend the decision-maker?**
Alarms and statuses must be one truth for every screen. If the frontend computed them, two screens could disagree. The frontend only displays, plus a few pure insight rules. (`00_START_HERE.md`)

**6. How do you start it?**
Run `start.bat`. It creates the Python environment if needed, installs packages, generates the model if it is missing, seeds the demo patients if the database is empty, starts the backend and frontend, and opens the browser. (`03_BACKEND.md`, section 8)

**7. What is the test status?**
The backend tests are in `tests/backend/`, the frontend tests run with `npm test` in `frontend/`, and the type check is `npx tsc -b`. The last recorded run before this guide: backend 854 passed, frontend 596 passed, type check clean. Those numbers come from earlier session notes, not from a run made for this guide. (`05_FRONTEND_TOUR.md`, "Testing the screens")

## Part B: the physics

**8. What is the pressure-drop ratio?**
Pressure drop across the patient's vessel divided by the pressure drop across the healthy reference, at the same flow. It equals total resistance over healthy resistance, R_total / R_base. (`02_PHYSICS_AND_SIMULATION.md`, Equation 5)

**9. Why does the flow cancel out?**
Both vessels see the same flow at the same moment, and pressure drop is flow times resistance. So the flow factor divides out, and the ratio depends only on the resistances. That is why the status is steady over a run. (`02`, Equation 5)

**10. What is Poiseuille's law and what does it imply?**
Resistance of a straight tube is 8ηL/(πr⁴). The radius is raised to the fourth power, so a small narrowing causes a large rise in resistance. (`02`, Equation 3)

**11. Is "50% narrowing" a radius or an area figure?**
In this project it is a radius (diameter) percentage. The open area left is then (1 − 0.5)² = 25%. (`01_MEDICAL_BACKGROUND.md`, "Stenosis")

**12. How is the lesion's extra resistance computed?**
From Equation 4: 8ηL_sten/π × (1/r_eff⁴ − 1/r0⁴), using the narrowed radius and the healthy radius. (`02`, Equation 4)

**13. What does a 10% narrowing give as a ratio?**
About 1.0786. At 50%, 3.25. At 80%, about 94.6. Those numbers are the basis of the thresholds. (`02`, "Why +8% is about 10% narrowing")

**14. Where do the warning and critical thresholds come from?**
From the synthetic severity bins: the healthy/mild boundary at 10% narrowing and the mild/moderate boundary at 50%. Converting those into ratios gives +8% and +225%. (`02`; `config/alarm_thresholds.json`)

**15. Are the thresholds clinical?**
No. They are derived from the simulator's own bins and are labelled "Synthetic thresholds, not clinically validated" in the app. (`02`; `05`)

**16. What is the stent model?**
Residual narrowing = pre-stent narrowing × (1 − effectiveness). It changes only the input. The docstring says stenting is a different parameter, never a different code path. (`02`, Equation 9)

**17. Is the stent modelled mechanically?**
No. The mesh, the drug and the healing response are not modelled. The docs list this as a limitation. (`01`; `docs/mathematical_model.md` §5)

**18. What is the waveform?**
Flow Q(t) = Q_mean × (1 + A × sin(2πt/T)), with T = 60/HR. At 75 bpm, T = 0.8 s. (`02`, Equation 6)

**19. Why is flow never negative?**
Because A is less than 1, so 1 + A sin(...) stays above zero. (`02`, Equation 6)

**20. What is the pressure model's outlet?**
A fixed 60 mmHg reference. The inlet pressure is 60 plus the pressure drop. (`02`, Equation 7)

**21. How is a healthy reference made?**
The same vessel and settings with 0% narrowing and no stent, run through the same code. (`backend/app/services/healthy_reference.py`)

**22. How does progression work?**
A prescribed schedule lowers the stent's effectiveness over a time window. Each heartbeat moves the narrowing by at most 1 percentage point. The schedule is time-compressed and synthetic, not biological. (`backend/app/services/progression.py`)

## Part C: the backend and alarms

**23. What does the backend stream, and how often?**
A frame per patient about 25 times a second on the detail stream, and the ward summary about 4 times a second. (`03_BACKEND.md`, sections 2 and 3)

**24. What is `published_at` for?**
It is one clock, stamped by the backend when a frame is published. Live points, history and alarm markers all use it, so they line up. (`03`, section 3; `06`)

**25. How are alarms raised?**
A status of deviating raises a warning. A status of significantly deviating raises a critical. The alarm engine decides; the frontend displays. (`03`, section 4)

**26. What is hysteresis and why is it needed?**
Without it, a value hovering near a threshold would make the alarm flicker on and off. Here an improvement must hold for 10 simulated seconds before the alarm clears or drops a level. Escalation is never delayed. (`03`, "Hysteresis, with a timeline")

**27. Why is escalation immediate but improvement delayed?**
Missing a worsening is the dangerous error. Delaying a worsening alarm would be unsafe, while a short delay before clearing only costs a little time on screen. (`03`, section 4)

**28. What happens when an alarm is acknowledged?**
The sound stops for that alarm. The alarm remains visible while its condition lasts. Acknowledging does not clear it. (`03`, section 4)

**29. What does "notify doctor" do?**
It records a time on the alarm and logs an event. No message is sent to anyone. (`03`, section 4; `04`)

**30. How many alarms does the log keep?**
The newest 200 records for the current run. It lives in memory. (`03`, section 4)

**31. How is history kept?**
Full resolution (about 4 samples a second) for the newest 300 s, then one point per simulated second up to 1800 s, plus per-beat summaries. (`03`, section 5)

**32. Why per-beat summaries?**
A heartbeat is the natural unit of a pulse. Plotting the mean with a min–max band per beat shows the pulse without raw noise. (`03`, section 5)

**33. What is the database for?**
Records: patients, procedures, vessels, lesions, stents, monitoring sessions, measurements, predictions and events. The live ward data is in memory. (`03`, section 6)

**34. How does the seed script stay safe to run twice?**
It creates only missing demo patients and updates stent values in place if they changed. `start.bat` also skips the seed when patients already exist. (`03`, section 6; `08` Q35 below)

## Part D: the classifier

**35. Why not seed the database again on every start?**
Running the seed twice could duplicate patients. The launcher counts first and seeds only when the count is zero. (`03`, sections 6 and 8)

**36. What does the classifier predict?**
One of four severity classes: healthy, mild, moderate, severe. (`04`, section 2)

**37. What are the 17 features?**
Flow, pressure and pressure-drop statistics, velocity statistics at the narrowing, and four run settings: heart rate, baseline radius, mean flow and amplitude. (`04`, section 1.4)

**38. Why are some features "run settings"?**
The simulator knows its settings, so the live app can supply them. A real monitor would not know them directly. This is a stated limitation. (`04`, Limitations)

**39. What is leakage, and how is it prevented?**
Leakage is an input that reveals the label. The true narrowing, the effectiveness and similar columns are listed as forbidden, and the feature builder enforces the list. (`04`, section 1.5)

**40. Why is the split by case, not by window?**
Windows from one run overlap, and stent pairs share a case. Splitting by window would let near-duplicates leak from training into testing and inflate the score. (`04`, section 1.6)

## Self-quiz

Try the questions first, then check the answers.

**Q1. What is the pressure-drop ratio of a vessel with 50% narrowing?**
A: 3.25. (`02`, Equation 5)

**Q2. Which status is a ratio of 2.0?**
A: Deviating (above 1.08 and up to 3.25). (`02`, status bands)

**Q3. A patient's stent effectiveness is 0.85 and pre-stent narrowing is 80%. What is the residual narrowing?**
A: 12%. (`02`, Equation 9)

**Q4. Why does the flow not affect the ratio?**
A: Both vessels have the same flow at each moment, so it divides out of the ratio. (`02`, Equation 5)

**Q5. A value goes from critical to warning, and stays at warning for 6 seconds, then returns to critical. What happens to the alarm?**
A: The improvement did not hold for 10 seconds, so the critical alarm stays. The hold restarts only when another improvement begins. (`03`, hysteresis)

**Q6. The status goes from warning to critical in one reading. Does the hold apply?**
A: No. Escalation acts at once. (`03`, section 4)

**Q7. What does "acknowledge" do?**
A: It stops the sound for that alarm. The alarm stays visible while its condition lasts. (`03`, section 4)

**Q8. What do the 17 features describe?**
A: Statistics of flow, pressure, pressure drop and velocity over a 2-beat window, plus four run settings. (`04`, section 1.4)

**Q9. What are the bookkeeping columns, and are they inputs?**
A: run_id, window_index, window_start_s, window_end_s and n_cycles_in_window. They are not inputs. (`04`, section 1.4)

**Q10. Why is the validation set separate from the test set?**
A: Validation chooses the model. Test is used once, at the end, to report the score, so it stays an honest measure. (`04`, section 2.3)

**Q11. Which class does the model get wrong most often in the test set?**
A: Healthy, which is called mild 21 times out of 96. Mild is called healthy 9 times. (`04`, section 2.4)

**Q12. Is the accuracy of 92% a clinical accuracy?**
A: No. It is accuracy on simulated windows, from a synthetic dataset. (`04`, Limitations)

**Q13. What does `ml_agrees_with_status` return when there is no prediction yet?**
A: Null, meaning no claim either way. (`04`, section 4.3)

**Q14. What is the frontend's role in alarms?**
A: It displays them, and it applies only presentation logic. The backend decides the status and the alarm. (`00`; `06`)

**Q15. What clock does the history use, and why does it matter?**
A: The backend's `published_at`, stamped once per frame. Using one clock keeps live points, history and alarm markers aligned. (`03`, section 3; `06`)
