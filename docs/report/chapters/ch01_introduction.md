# Chapter 1 — Introduction

## 1.1 Background

The coronary arteries supply the heart muscle with blood. When an atherosclerotic lesion narrows a coronary artery, the lumen through which blood must pass becomes smaller, the resistance of the segment rises, and a larger pressure drop is needed to drive the same flow across it. Gould, Lipscomb and Hamilton described the physiological basis for judging when such a narrowing becomes significant, using the ratio of maximal to resting coronary flow, the coronary flow reserve [1]. In clinical practice the functional severity of a narrowing is now commonly assessed by fractional flow reserve (FFR), a pressure-derived index measured with a pressure wire during maximal hyperaemia [3]; using it to guide percutaneous coronary intervention (PCI) was shown to improve outcomes compared with guidance by angiography alone [4].

A narrowed artery is commonly treated by PCI with a stent, a metal scaffold that holds the vessel open. A stent does not always remain fully effective. In-stent restenosis, a gradual re-narrowing of the treated segment over the following months, is one of the two main causes of stent failure, together with stent thrombosis [5], [6]. Drug-eluting stents reduced its incidence but did not remove it [5].

The relationship between the degree of narrowing and the resulting pressure and flow is therefore central to both the diagnosis and the follow-up of coronary disease. It is also difficult to explore directly: measuring it requires invasive catheterisation, and modelling it in detail requires computational fluid dynamics (CFD) on patient-specific geometry [13], [14]. Neither is available to most students, and neither runs at the speed of an interactive teaching tool.

This project, StentGuard, built a software system that makes this relationship visible and inspectable. It simulates pulsatile blood flow through a single coronary segment that is healthy, narrowed or stented, classifies the simulated flow signal with a machine-learning model, and streams both to a web dashboard in which a stented patient is shown next to a simulated healthy version of the same vessel. A ward view monitors all seven synthetic stented patients at once and raises simulated alarms when a patient's comparison status changes. Fig. 1.1 gives the conceptual setting and Fig. 1.2 the three vessel states that the system represents.

![Fig. 1.1](../figures/stentguard-coronary-flow-illustration.png)

*Fig. 1.1 Coronary flow concept illustration (conceptual, not to scale).*

![Fig. 1.2](../figures/stentguard-vessel-scenarios.png)

*Fig. 1.2 Healthy, stenosed and stented vessel states in the simplified model.*

**StentGuard is not a medical device.** It does not diagnose, treat or monitor real patients, and it has not been clinically validated. Every pressure, flow and velocity value it shows is the output of a simplified, reduced-order simulation, every prediction comes from a classifier trained only on synthetic data, and every "patient" in it is a synthetic record. The same statement is shown permanently in the user interface and is attached to every prediction that the application programming interface (API) returns. In StentGuard one simulator call takes about 2 ms (Section 3.1.2).

## 1.2 Motivation

Three needs motivated the project.

The first is a teaching and research need for a model of stenosis haemodynamics that is fast, transparent and fully inspectable. Full three-dimensional CFD resolves the flow field in detail but requires meshing, boundary conditions and computing time [13], and CT-based FFR computation is a specialised pipeline [14]. Reduced-order (zero-dimensional) models represent a vessel segment by lumped resistances and run in milliseconds [10]. Because one simulator call is so fast, the same model could generate a training dataset of 280 runs and also drive a live display (Chapter 5).

The second is the question of whether a classifier can learn the severity of a narrowing from the kind of pressure and flow signals that such a model produces. Machine-learning models trained on synthetic data have been used in related work to approximate CFD-based FFR [15]; this project asked the simpler question for a reduced-order model, with every step of dataset construction, model selection and evaluation recorded.

The third is the follow-up setting. A single snapshot of a stented vessel says little about whether it is changing. The project therefore built a continuous monitor that compares a patient's vessel with a simulated healthy reference at every frame, raises an alert when the comparison crosses a threshold, and can play a prescribed, time-compressed re-narrowing so that such a change can be watched as it happens.

The original design rationale for the project is recorded in the early architecture draft, and the system that was actually built is described in the as-built architecture document (Appendix D).

## 1.3 Problem statement

The relationship between coronary narrowing, stenting and the resulting pressure and flow is central to interventional cardiology but hard to explore without invasive measurements or specialised simulation tools. The problem addressed by this project was to build an open, end-to-end software system that (a) simulates pulsatile flow through a healthy, stenosed or stented coronary segment with a reduced-order physical model whose every assumption is stated, (b) generates a reproducible synthetic dataset from that model and trains a classifier of flow-state severity on it under a pre-declared evaluation protocol, and (c) presents a stented patient's simulated vessel continuously beside a simulated healthy reference of the same vessel, with a numerical comparison, a status that changes when defined thresholds are crossed, and the classifier's output, so that a change in the vessel can be observed as it happens.

The following were explicitly outside the scope of the problem (Appendix D lists the sources):

- **Clinical use.** The system is not a medical device, makes no diagnostic claim and uses no real patient data.
- **Three-dimensional CFD.** The physical model is zero-dimensional; there is no mesh, no Navier–Stokes solution and no spatial flow field.
- **Stent mechanics.** The stent is represented by a single effectiveness parameter; strut geometry, deployment, thrombosis and tissue response are not modelled.
- **FFR.** No quantity in the system is, or is presented as, fractional flow reserve. The pressure-drop ratio used by the monitor is a comparison with a simulated reference, not a clinical index.
- **Deep learning and GPU computation.** Baseline classifiers on a single CPU were the target.
- **Production deployment.** There is no authentication, no multi-user system and no cloud deployment.

## 1.4 Objectives

The objectives below are stated as they were achieved; each is developed in the chapter indicated.

1. **A reduced-order physical model.** To implement an algebraic, zero-dimensional model of pulsatile flow through a single coronary segment, in which narrowing raises the resistance through a Hagen–Poiseuille relation and a stent reduces the narrowing through a single effectiveness parameter (Section 5.1).
2. **A reproducible synthetic dataset.** To generate labelled training data from seeded parameter sweeps of that model, with feature windows, a split by case so that related runs never cross between training and test data, and mechanical checks against leakage of the label into the features (Section 5.2).
3. **A flow-state classifier chosen by a fixed protocol.** To train three candidate classifiers with fixed hyperparameters, select one on the validation split alone, refit it, and evaluate it once on a held-out test split (Section 5.3). A Random Forest was selected.
4. **A continuous, patient-linked monitor.** To record synthetic patients, vessels, lesions and stents in a database, derive each patient's simulation from those records, and stream it without a time limit beside a simulated healthy reference, with a per-frame comparison, a three-level status and alerts when the status changes (Chapter 4; Sections 5.4 and 5.5).
5. **A simulated progression.** To let a stent's effectiveness decline along a prescribed, time-compressed schedule during monitoring, so that a change in narrowing, comparison status and classifier output can be demonstrated live, together with a trend estimate of the time to the next threshold (Section 5.6).
6. **A ward view with alarms.** To monitor every stented patient at once on one screen, with a summary tile for each patient, a visible and audible alarm for each status change, acknowledgement and silencing of alarms by the user, and a record of every alarm in the event history. The alarm rules are stated in Section 5.8, and the ward is measured in Section 8.4.
7. **Verification and reproducibility.** To support every component with automated tests and to record the dataset and model runs so that they can be reproduced (Chapter 7; Appendix D). At the time of writing, 1,738 Python tests and 466 frontend tests passed (Table 7.1).

## 1.5 Scope

The system covers a single vessel segment with one lesion. The segment has a default radius of 2.0 mm and length of 40 mm, and the lesion a default length of 6 mm (Section 5.1). Flow is imposed as a single-harmonic pulsatile waveform at a configurable heart rate, the fluid is treated as Newtonian, the vessel wall as rigid, and the downstream circulation as one fixed reference pressure (Section 5.1). Severity is expressed as one of four synthetic classes: healthy (0–9 % narrowing), mild (10–49 %), moderate (50–69 %) and severe (70–99 %). These classes are a labelling convention for the dataset, not a clinical grading scale (Section 5.2).

The classifier was trained and evaluated only on data generated by the same simulator. Its reported accuracy therefore measures agreement with that simulator, not with real patients (Section 9.1). The data were divided once into training, validation and test splits, with no cross-validation, and the test split was evaluated exactly once (Section 5.3).

The ward view and its alarms are part of the same scope. The ward starts one monitoring session for each patient who has a deployed stent, so that seven patients are monitored at once. Its alarms are simulated: they follow the comparison status of the simulated patient, use thresholds defined by this project, and are not a clinical alarm system. Alarm sound and browser notifications are provided by the interface, and they were tested only in the browser used for the report (Section 9.1).

The monitor runs on a single machine. Running simulations are held in memory and are lost if the backend restarts; patient records and monitoring history are kept in a local SQLite database (Section 4.4; Section 9.1). The simulated progression is a prescribed schedule, not a model of the biology of restenosis, and its time scale is compressed to minutes for demonstration (Section 5.6).

## 1.6 Organisation of the report

Chapter 2 surveys the literature on coronary stenosis and in-stent restenosis, reduced-order and CFD models of blood flow, machine learning for flow assessment and existing tools, and identifies the gap this project addresses. Chapter 3 states the hardware, software, functional and non-functional requirements of the system. Chapter 4 presents the system design: architecture, modules, data flow, database, API and user interface. Chapter 5 describes the methodology: the physical model, dataset generation, the machine-learning pipeline, the healthy reference and comparison, continuous streaming and the progression model. Chapter 6 describes the implementation and its main algorithms. Chapter 7 covers testing and the verification runs. Chapter 8 presents and discusses the results. Chapter 9 sets out the limitations and future work, and Chapter 10 concludes the report.
