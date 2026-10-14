# UI/UX audit: StentGuard dashboard (before the redesign)

Captured on commit `1793f49`. Screenshots are in `docs/ui/before/`:

- `1366x768/` and `1920x1080/`: full-page captures of the patient list, Patient A, Patient E at 00:30, and the Add-patient form. The Add-patient form has since been removed (`19f77ca`), so its capture is historical only.
- `viewport-1366x768/patient-e-0030.png` and `viewport-1920x1080/patient-e-0030.png`: exact viewport captures of Patient E at 00:30, the view the audit is based on.

Severity: **high** = blocks a task or misleads; **medium** = slows the user or looks unprofessional; **low** = polish.

"Verified" means I checked it in a screenshot or the code. "To verify" means I have not measured it yet, and Part E must check it.

## Visual hierarchy: can someone tell in 3 seconds who this is and whether they are OK?

1. **High. The patient's health status is not the first thing you see.** In `viewport-1366x768/patient-e-0030.png` the top of the page is an alert banner, then a "Currently monitoring" header with a "MONITORING: RUNNING" badge. That badge describes the *process*, not the patient. The health result ("Deviating") sits far down in the comparison panel. Verified.
2. **High. The page has no single primary status.** The status is repeated in the banner, the comparison panel, the ML panel and the status band, with different wording in each. Verified.
3. **Medium. The alert banner pushes the patient header off-screen.** The banner sits above the header and takes about 120 px, and the page loads scrolled down, so the header is hidden at 1366x768. Verified.
4. **Medium. The disclaimer takes a large yellow box on every view**, above the patient content, instead of a thin bar. Verified in `01-patient-list.png` and `02-patient-a-monitoring.png`.
5. **Medium. The patient list shows an extra "No patient selected" strip** between the status panel and the card grid. It adds no information. Verified in `1920x1080/01-patient-list.png`.

## Clutter

6. **High. The monitoring page is very long.** At 1920x1080 the full page is about 7,600 px. The Patient E view stacks eight charts, two readout panels, a comparison table, an ML panel, an event timeline and a status band in one column. Verified in `1920x1080/03-patient-e-0030-first-banner.png`.
7. **Medium. Readings are repeated.** Pressure, flow and velocity appear in the live readouts, again in the comparison table, and again in the charts. Verified.
8. **Medium. Stent and vessel details are repeated on each patient card** ("Lesion before stent", "Narrowing after stent", "Deployment"). The card reads as a data table. Verified in `01-patient-list.png`.

## Developer-tool look

9. **High. Copy uses developer and internal wording.** Examples in the screenshots: "Status: ok (model loaded: true)", "Dataset 0.1.0", "Session ID 4c51a355-...", "Clinical: LAD segment 1", "random_forest_v1 (random_forest)", and "Runs continuously until you stop it -- no time limit." The double hyphens ("--") look like unformatted text. Verified.
10. **Medium. Monospace is used for ordinary values.** The session ID and the readouts use a monospace font, which mixes with the proportional font elsewhere. Verified in `viewport-1366x768/patient-e-0030.png`.
11. **Medium. Status markers are ad hoc.** "!" and "!!" are used as severity icons, not a consistent icon set. Verified in `01-patient-list.png`.

## Colour and contrast

12. **High. The Start Monitoring button looks disabled while it is enabled.** It has pale teal fill with white text, which is low contrast. It also looks the same when the session is running and the button is unavailable. Verified visually. The exact contrast ratio is **to verify** (Part E).
13. **Medium. Small uppercase labels are low contrast.** Labels such as "PRESSURE, PROXIMAL", "SESSION ID" and "VESSEL" are small grey text on a light grey panel. The ratio is **to verify** (Part E).
14. **Medium. Status colours are used in more than one meaning.** Amber is used for "deviating" and also for the disclaimer and the alert banner, so a deviating patient and a disclaimer look alike. Verified.

## Spacing, fonts, buttons

15. **Medium. Font sizes are inconsistent.** Uppercase labels, body text, chart captions and readout values use many sizes that are close to each other, with no clear scale. Verified in `viewport-1366x768/patient-e-0030.png`.
16. **Low. Buttons have inconsistent styles.** "Start Monitoring" is filled, "Stop" is a red outline, "Pause" and "Resume" are plain, and "Dismiss" and "← All patients" use another style. Verified.

## Charts

17. **Medium. Chart axis ticks are unhelpful.** The time axis shows ticks at 6.8, 19.0 and 31.3, which are not round numbers. Verified in `1920x1080/03-patient-e-0030-first-banner.png`.
18. **Medium. Chart legends are small and sit below each chart.** The line key uses text such as "Patient's solid current...", so a reader has to match colours by reading a long sentence. Verified.
19. **Medium. Threshold lines are present but small.** The deviation chart labels its thresholds, but the labels are small and sit close to the lines. Verified.
20. **Low. The two charts with the same time axis do not share a common scale** when viewed on one screen. Verified in the full-page capture.

## Loading, error and empty states

21. **Medium. Loading is plain text.** The patient list shows "Loading patients..." with no placeholder layout, so the page jumps when the data arrives. Verified in the code (`PatientList.tsx`).
22. **Medium. The "Connecting" state is not explicit.** The stream status appears in the status band with a small badge. Verified in the code.
23. **Medium. Error states have no retry.** Errors are plain `role="alert"` text with no button. Verified in the code (`StatusOverview.tsx`, `PatientList.tsx`).
24. **Low. The empty state refers to a form that has been removed** ("add one under Add patient below"). Fixed in `19f77ca`, which now points to the seed script.

## Feedback after clicks

25. **Medium. Start, Stop and Pause give no confirmation.** The status changes, but there is no toast or inline message saying what happened. Verified in code and the screenshots.
26. **Low. Clicking a patient does not reset the scroll position.** The monitoring view loads scrolled down, and the banner is cut off at the top. Verified in `viewport-1366x768/patient-e-0030.png`.

## Keyboard and focus

27. **High. Keyboard access and visible focus are not verified.** The patient cards are `<button role="option">` elements inside a listbox, which is an unusual pattern for a card grid. The focus ring is **to verify** in Part E.

## Feature checks

28. **Verified in the run.** Patient E's first banner shows "at simulated time 00:24 (24.61 s)" for this run. The task's reference value is 24.65 s. The difference depends on when the run starts, so Part E will check the banner times across a full 90-second run.

## Summary

- High: 6 items (1, 2, 6, 9, 12, 27).
- Medium: 17 items.
- Low: 4 items.
- Total: 27 numbered items (item 28 is a note, not a problem).
- Items marked "to verify" (12, 13, 27) need measurement in Part E.

## Part B status (design tokens and themes)

Marked after the token change, the theme toggle and the chart and canvas token work. Captures: `docs/ui/progress/part-b/`.

- Item 10 (monospace mixed with the proportional font): **fixed in Part B**. One family; live readouts use tabular numerals.
- Item 13 (low-contrast uppercase labels): **fixed in Part B**. The faint text token is now 5.11:1 on the sunken surface and 5.44:1 on the surface in light mode (was about 3.3:1). Dark mode is 6.11:1 and 5.80:1.
- Item 15 (inconsistent font sizes): **fixed in Part B**. Sizes now come from a seven-step type scale.
- Item 14 (amber used for both the disclaimer and the deviating status): **not fixed**. The disclaimer's colour is a Part C decision because the disclaimer becomes a thin bar there.
- Item 11 (ad hoc "!" and "!!" status markers): **not fixed**. Part B fixes the colours; the icon set is Part C.
- Item 12 (Start button looks disabled while enabled): **not fixed**. Needs the Part C button redesign and a Part E check.
- Item 16 (inconsistent button styles): **not fixed**. Part C.
- Items 1 to 9, 17 to 27: outside Part B's scope (layout, copy, chart axes, states, keyboard), recorded in their own parts.

## Part C1 status (patient list, monitoring header, disclaimer bar)

Captures: `docs/ui/progress/part-c1/1366x768/` and `docs/ui/progress/part-c1/1920x1080/` (light theme).

- Item 1 (can someone tell who this is and whether they are OK in 3 seconds): **fixed in Part C1**. The header shows the patient name, vessel, stent summary, a large status badge and the clock.
- Item 3 (alert banner pushes the header off-screen): **partly fixed**. The banner now sits under the header. The app title and the status-overview card still stack above the header; that is Part C2/D.
- Item 4 (disclaimer as a large block): **fixed in Part C1**. It is a one-line bar with the full notice in a disclosure.
- Item 5 (extra "No patient selected" strip on the list): **not fixed**. It is still the list header; removal is a Part C2 decision.
- Item 8 (repeated stent and vessel facts on each card): **fixed in Part C1**. Cards show vessel, stent, effectiveness and narrowing after stent only; lesion and deployment are dropped.
- Item 9 (developer copy): **partly fixed**. The header and disclaimer copy changed. "Status: ok (model loaded: true)" and the session ID still read as developer output.
- Item 11 (ad hoc "!" and "!!" markers): **not fixed**. Still used; the icon set is a later decision.
- Item 12 (Start button looks disabled while running): **not fixed**. It is disabled while running, which is correct, but it looks like the enabled style; Part D adds the reason.
- Item 14 (amber used for both the disclaimer and deviating): **fixed in Part C1**. The disclaimer is a neutral bar with an accent edge; amber now means deviation.
- Item 16 (inconsistent button styles): **not fixed**.
- Item 26 (no scroll reset on patient click): **not fixed**.
- Item 27 (keyboard focus): **partly fixed**. Patient cards have a visible focus ring. A full keyboard check is Part E.
- Items 2, 6, 7, 10, 13, 15, 17 to 25: unchanged in this part (layout below the header, charts, states, and Part B items already recorded above).

## Part C2 status (monitoring layout, charts, leftovers)

Captures: `docs/ui/progress/part-c2/1366x768/` and `docs/ui/progress/part-c2/1920x1080/` (light, plus Patient E at 01:20 in dark).

- Item 3 (app title and status card sitting above the header): **partly fixed**. The status card moved to the bottom of the page. The brand block still sits above the header, at about 180 px at 1366 wide.
- Item 5 ("No patient selected" strip): **fixed in Part C2**. The list has no header; the header only appears once a patient is open.
- Item 9 (developer copy): **partly fixed**. The status overview now reads "Backend online, model loaded". The band reads "Running" and "Connected", and the session ID is inside More detail. The core MonitoringStatus component still shows "Status: stopped".
- Item 11 ("!" and "!!" markers): **fixed in Part C2**. Each status has its own icon shape: a check, a triangle, or an octagon, each with text.
- Item 12 (Start looks disabled while enabled): **partly fixed**. While monitoring, Start is disabled and the reason is shown as its title and in the messages area. The style is unchanged.
- Item 16 (button styles): **fixed in Part C2**. Back, Start, Stop, Pause and Resume share one control height. Start is primary, Stop is danger, the others are secondary.
- Item 26 (no scroll to top on patient open): **fixed in Part C2**.
- Item 2 (overall status repeated in several places): **not fixed**. The comparison and ML panels still repeat the overall status.
- Item 6 (page length): **partly fixed**. The primary charts are in rows; More detail holds the rest.
- Item 7 (readings repeated): **not fixed**.
- Open from this part: the deviation chart's section heading and its figure caption repeat the same title.

## Part D status (loading, error and empty states; open items)

Captures: `docs/ui/progress/part-d/1366x768/` and `docs/ui/progress/part-d/1920x1080/`. Part C2 screens were recaptured on the same build: `docs/ui/progress/part-c2/`.

- Item 2 (overall status repeated in several places): **not fixed**. The header badge, the comparison panel and the ML card each show it. Keeping one needs a decision on which one stays.
- Item 3 (brand block above the header): **partly fixed**. The brand is one row (name, subtitle and research tag). It still sits above the monitoring header, which is deliberate: it identifies the product.
- Item 6 (page length): **not fixed**. The clinical status and the events list still sit below the charts; More detail is closed at 1366 width.
- Item 7 (repeated readings): **not fixed**. The live readings above each vessel repeat values in the charts and the comparison table. Choosing which to keep is a product decision.
- Item 9 (developer copy): **partly fixed**. MonitoringStatus now reads "Running" and "Stopped"; the header badge still reads "Monitoring: running".
- Item 12 (disabled Start styling): **fixed in Part D**. Disabled primary buttons are a neutral dashed style, so they no longer look enabled.
- Deviation chart title repeated by its caption: **fixed in Part D**. Filtered chart rows show the caption only.
- Open from the screenshots: the "Monitoring started" notice stays on screen for the whole run. It should clear after a few seconds; not done in this part.

## Part E status (partial; final polish not finished)

- Item 6 (page length): **not fixed, by decision**. The event timeline stays in More detail. The alert banner surfaces each status change at the top of the monitor.
- Item 9 (developer copy): **fixed in Part E**. The header uses "Running", "Paused", "Stopped" and "Connecting...", with no "Monitoring:" prefix.
- The "Monitoring started" notice clears on its own after about four seconds. Error alerts stay until resolved.
- Layout check: the capture script now reports horizontal scroll and anything drawn past the viewport edge. The patient list at 1366 passes.
- Not done in this part: item 2 (the comparison and ML panels still repeat the overall status), item 7 (the comparison panel still repeats chart readouts), the axe accessibility run, the full review of docs/ui/after, the keyboard-only walkthrough, the 90-second run, and the final audit counts.

## Part E2 status (items 2 and 7)

Captures: `docs/ui/progress/part-e2/1920x1080/patient-e-0120.png` (full page, Patient E at 01:20, light theme). The plan is `scripts/ui/plans/part-e2.json`.

- Item 2 (overall status repeated in several places): **fixed in Part E2**. The header badge is the one place the overall status is shown. The comparison panel no longer shows its own status badge, its status sentence, or the physics result block. The ML card shows the ML flow state once and no status. The physics-vs-ML disagreement note stays, with its link to the known limitation.
- Item 7 (readings repeated): **fixed in Part E2**. The charts keep their live readouts. The comparison panel shows only what the charts do not: narrowing after stent, lumen area (mm² and % of healthy), peak pressure drop and peak velocity as differences and ratios, resistance as a ratio, and the absolute pressure and flow differences. The raw pressure drop, velocity and narrowing values, and the duplicate ML class, were removed from the panel.
- Not changed in this part: the alert banners still name the status at each change, by design. The monitor status band still shows its own "Running" and "Connected" chips and the ML chip. Both are outside items 2 and 7 and are left for a later decision.
