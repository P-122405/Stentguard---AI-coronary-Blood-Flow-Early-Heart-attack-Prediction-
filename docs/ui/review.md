# UI review: current screens

This review covers the screens as they stand at the end of the ward work. It lists
what was captured, what was looked at, what was found and what was fixed. The
captures are in `docs/ui/after/` (patient view, from `scripts/ui/plans/part-e4.json`,
with an axe scan per shot) and `docs/ui/after/ward/` (ward view, from
`scripts/ui/ward-capture.ts`, seven patients at about 30 s). Blood-flow captures are
in `docs/ui/progress/blood-flow/`, and layout checks in `docs/ui/progress/fit/` and
`docs/ui/progress/ward/`.

## Captures and checks

- Patient view, 1920x1080 and 1366x768, light and dark: patient list, Patients A, D
  and E, connecting, backend unreachable, model not loaded, stream dropped, patient
  not found, empty states, loading. Axe: 0 serious or critical violations at both sizes.
- Ward view, 1920x1080 and 1366x768, light and dark, seven patients at about 30 s:
  stopped, started (alarms raised at start), after acknowledging, attached patient.
  Axe: 0 serious or critical violations.
- Blood flow, 1920x1080, dark: Patient A and Patient D were captured this round
  (`docs/ui/progress/blood-flow/1920x1080/patient-a-dark.png` and `patient-d-dark.png`).
  The earlier light captures are unchanged.
- Vessel labels in both themes: the label colour (`--text-muted`) is 5.6:1 or better
  against the canvas in both themes, so WCAG AA holds without a halo. The labels sit
  above and below the lumen, and the particles are clipped to the lumen, so they never
  overlap a label.

## Problems found and fixed

- The 1366x768 patient view had a deviation chart cut off at the fold. The chart is
  full-width and scales with the card, so it rendered about 440 px tall. On short
  windows the chart height is now capped to 26vh with its aspect ratio kept. The header,
  alert banner, chart and the first line of its legend fit without scrolling. The
  chart's note sits just below the fold. This is accepted for 768 px height and is
  noted here rather than hidden.
- The 1366x768 ward view had five alarm rows, which pushed every patient tile below
  the fold. The alarm rows and the ward header are now tighter. The tiles' names,
  statuses and metrics show in the first screen. The sparklines sit below the fold.
- The alarm cause text read "significantly deviating to significantly deviating" for a
  restarted ward. Fixed in `aad4964`. Alarms present at start now read "... at ward
  start".

## Open

- At 1366x768 the ward's sparklines and the chart note are below the fold. Both are
  secondary, and the rest of each tile fits.
- Phone widths were not checked for the ward view.
- Sound, desktop notifications and the tab title flash were not heard or seen in a real
  browser session. They are covered by unit tests only.
