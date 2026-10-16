/**
 * Part E4 verification for the StentGuard dashboard (Playwright, Chromium, headless).
 *
 * Runs against the app that is already started (backend on http://127.0.0.1:8000).
 *
 *     node scripts/ui/verify-e4.ts --mode keyboard
 *     node scripts/ui/verify-e4.ts --mode run90
 *
 *   keyboard  keyboard-only walkthrough at 1366x768: Tab to a patient, open it (monitoring
 *             starts), open More detail, step a chart with the arrow keys, stop, go back.
 *             Every step records whether the focused element shows a visible focus ring.
 *   run90     Patient E monitored for 90 seconds; prints every alert banner with the time
 *             it appeared on the wall clock and the simulated time it reports.
 *
 * Exits 1 if a keyboard step fails or a focus ring is missing.
 */
import { createRequire } from "node:module";

const require = createRequire(new URL("../../frontend/package.json", import.meta.url));
const { chromium } = require("playwright");

const baseUrl = "http://127.0.0.1:8000";
const mode = process.argv[process.argv.indexOf("--mode") + 1];

type Snap = { step: string; tag: string; label: string; testid: string; focusVisible: boolean; outline: string };

const snapshot = (page: import("playwright").Page, step: string): Promise<Snap> =>
  page.evaluate((stepName) => {
    const el = document.activeElement as HTMLElement | null;
    if (!el || el === document.body) return { step: stepName, tag: "body", label: "", testid: "", focusVisible: false, outline: "" };
    const text = (el.getAttribute("aria-label") || el.innerText || el.textContent || "").trim().replace(/\s+/g, " ");
    return {
      step: stepName,
      tag: el.tagName.toLowerCase(),
      label: text.slice(0, 60),
      testid: el.getAttribute("data-testid") ?? "",
      focusVisible: el.matches(":focus-visible"),
      outline: getComputedStyle(el).outlineStyle,
    };
  }, step);

/** Press Tab until the focused element matches `pred`; every stop is recorded. */
async function tabUntil(
  page: import("playwright").Page,
  log: Snap[],
  step: string,
  pred: (s: Snap) => boolean,
  max = 60,
): Promise<Snap | null> {
  for (let i = 0; i < max; i += 1) {
    await page.keyboard.press("Tab");
    const s = await snapshot(page, step);
    log.push(s);
    if (pred(s)) return s;
  }
  return null;
}

async function keyboard() {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1366, height: 768 }, colorScheme: "light" });
  const page = await context.newPage();
  const log: Snap[] = [];
  const failures: string[] = [];
  const check = (ok: boolean, what: string) => {
    if (!ok) failures.push(what);
    console.log(`${ok ? "PASS" : "FAIL"}  ${what}`);
  };

  await page.goto(baseUrl, { waitUntil: "networkidle" });
  await page.getByTestId("patient-list").waitFor();

  // 1. Tab to a patient row.
  const row = await tabUntil(page, log, "tab to patient", (s) => s.testid.startsWith("patient-row-"));
  check(row !== null, "1 Tab reaches a patient row");
  check(row?.focusVisible === true && row.outline !== "none", "1 patient row shows a visible focus ring");

  // 2. Open it with Enter. Opening the patient starts monitoring.
  await page.keyboard.press("Enter");
  await page.getByTestId("monitor-header").waitFor({ timeout: 15000 });
  log.push(await snapshot(page, "open patient (Enter)"));
  await page.waitForFunction(() => document.querySelector('[data-testid="monitor-header-monitoring-status"]')?.textContent?.includes("Running"), null, { timeout: 20000 })
    .then(() => check(true, "2 opening the patient starts monitoring (header shows Running)"))
    .catch(() => check(false, "2 opening the patient starts monitoring (header shows Running)"));

  // 3. Open More detail with the keyboard.
  const more = await tabUntil(page, log, "tab to More detail", (s) => s.tag === "summary" && s.label === "More detail", 80);
  check(more !== null, "3 Tab reaches More detail");
  check(more?.focusVisible === true && more.outline !== "none", "3 More detail shows a visible focus ring");
  await page.keyboard.press("Enter");
  const detailsOpen = await page.evaluate(() => (document.activeElement?.closest("details") as HTMLDetailsElement | null)?.open ?? false);
  check(detailsOpen, "3 Enter opens More detail");

  // 4. Step a chart with the arrow keys.
  const chart = await tabUntil(page, log, "tab to chart", (s) => s.tag === "svg" && s.testid.endsWith("-svg"), 120);
  check(chart !== null, "4 Tab reaches a chart");
  check(chart?.focusVisible === true && chart.outline !== "none", "4 chart shows a visible focus ring");
  const markupBefore = await page.evaluate(() => document.activeElement?.innerHTML ?? "");
  for (let i = 0; i < 8; i += 1) {
    await page.keyboard.press("ArrowLeft");
  }
  const markupAfter = await page.evaluate(() => document.activeElement?.innerHTML ?? "");
  log.push(await snapshot(page, "arrow keys on chart"));
  check(markupBefore !== markupAfter, "4 ArrowLeft steps the chart; its drawn readout changes");

  // 5. Stop with the keyboard.
  const stop = await tabUntil(page, log, "tab to Stop", (s) => s.tag === "button" && s.label === "Stop", 120);
  check(stop !== null, "5 Tab reaches Stop");
  check(stop?.focusVisible === true && stop.outline !== "none", "5 Stop shows a visible focus ring");
  await page.keyboard.press("Enter");
  await page.waitForFunction(() => document.querySelector('[data-testid="monitor-header-monitoring-status"]')?.textContent?.includes("Stopped"), null, { timeout: 30000 })
    .then(() => check(true, "5 Enter on Stop: header shows Stopped"))
    .catch(() => check(false, "5 Enter on Stop: header shows Stopped"));

  // 6. Back to the patient list with the keyboard.
  const back = await tabUntil(page, log, "tab to All patients", (s) => s.testid === "back-to-patients", 120);
  check(back !== null, "6 Tab reaches All patients");
  check(back?.focusVisible === true && back.outline !== "none", "6 All patients shows a visible focus ring");
  await page.keyboard.press("Enter");
  await page.getByTestId("patient-list").waitFor({ timeout: 15000 })
    .then(() => check(true, "6 Enter on All patients returns to the patient list"))
    .catch(() => check(false, "6 Enter on All patients returns to the patient list"));

  await browser.close();
  const missing = log.filter((s) => s.tag !== "body" && !s.focusVisible).length;
  console.log(`focus stops recorded: ${log.length}; stops without a visible focus ring: ${missing}`);
  console.log(`keyboard walkthrough: ${failures.length === 0 ? "PASS" : `FAIL (${failures.length})`}`);
  if (failures.length > 0) process.exit(1);
}

async function run90() {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1366, height: 768 }, colorScheme: "light" });
  const page = await context.newPage();
  await page.goto(baseUrl, { waitUntil: "networkidle" });
  await page.getByTestId("patient-list").waitFor();
  const started = Date.now();
  await page.locator('[data-testid^="patient-row-"]', { hasText: "Patient E" }).first().click();
  await page.getByTestId("monitor-header").waitFor({ timeout: 15000 });

  const seen = new Map<string, { wall: string; simulated: string; clock: string }>();
  const clockAt = () => page.getByTestId("monitor-header-clock").textContent();
  const end = started + 90_000;
  while (Date.now() < end) {
    const banners = await page.locator('[data-testid="alert-banner"]').allTextContents();
    for (const text of banners) {
      const key = text.replace(/\s+/g, " ").trim();
      if (!seen.has(key)) {
        const simulated = key.match(/simulated time\s+([0-9:]+)\s*\(([0-9.]+) s\)/);
        const seenAt = key.match(/seen at\s+([0-9:]+)/);
        seen.set(key, {
          wall: new Date().toTimeString().slice(0, 8),
          simulated: simulated ? `${simulated[1]} (${simulated[2]} s)` : "not stated",
          clock: seenAt ? seenAt[1] : "not stated",
        });
      }
    }
    await page.waitForTimeout(500);
  }
  const finalClock = await clockAt();
  await browser.close();

  console.log(`elapsed wall time: ${Math.round((Date.now() - started) / 1000)} s; header clock at end: ${finalClock}`);
  console.log(`alert banners seen: ${seen.size}`);
  for (const [text, info] of seen) {
    console.log(`- wall ${info.wall} | simulated ${info.simulated} | banner says seen at ${info.clock}`);
    console.log(`  ${text.slice(0, 160)}`);
  }
}

if (mode === "keyboard") await keyboard();
else if (mode === "run90") await run90();
else {
  console.error("verify-e4: --mode keyboard | run90");
  process.exit(2);
}
