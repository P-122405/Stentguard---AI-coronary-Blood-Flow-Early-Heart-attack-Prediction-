/**
 * Screenshot capture for the StentGuard dashboard (Playwright, Chromium).
 *
 * Runs against an app that is already started (backend on http://127.0.0.1:8000
 * serves the built frontend). Each shot in the plan gets a fresh page so every
 * monitoring run starts its clock from zero.
 *
 * Usage (from the repository root):
 *
 *     node scripts/ui/capture.ts --plan scripts/ui/plans/audit.json --out docs/ui/before --size 1366x768
 *     node scripts/ui/capture.ts --plan scripts/ui/plans/audit.json --out docs/ui/before --size 1920x1080 --only patient-list
 *     node scripts/ui/capture.ts --plan scripts/ui/plans/part-e3.json --out docs/ui/progress/part-e3/1366x768 --size 1366x768 --axe true
 *
 *   --axe true   also runs an axe scan per shot (results in <out>/axe/); exits 1 on any serious or critical violation.
 *
 * Plan file: a JSON array of shots, each one of
 *   { "name": "02-patient-a",         "view": "monitor", "patient": "Patient A", "waitSec": 5 }
 *   { "name": "03-patient-e-0030",    "view": "monitor", "patient": "Patient E", "waitSec": 30 }
 *   { "name": "01-patient-list",      "view": "list" }
 *   { "name": "04-add-patient",       "view": "add-patient" }
 *   { "name": "err-backend-down",     "view": "list", "abortRoutes": ["**\/api\/**"] }
 *
 *   view        "list" (patient list), "monitor" (select patient, start, wait), "add-patient"
 *   patient     patient name as shown on the card (monitor view only)
 *   waitSec     simulated elapsed seconds to wait for before the screenshot (monitor view only)
 *   theme       optional "light" | "dark" (defaults to the --theme flag, then light)
 *   abortRoutes optional URL globs whose requests are aborted, to reproduce error states
 *
 * Playwright is a frontend dev dependency, so it is resolved from frontend/node_modules.
 */
import { createRequire } from "node:module";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";

const require = createRequire(new URL("../../frontend/package.json", import.meta.url));
const { chromium } = require("playwright");
const { AxeBuilder } = require("@axe-core/playwright");

type Shot = {
  name: string;
  view: "list" | "monitor" | "add-patient";
  patient?: string;
  waitSec?: number;
  theme?: "light" | "dark";
  abortRoutes?: string[];
  /** URL globs whose requests never get a response (keeps a loading state on screen). */
  holdRoutes?: string[];
  /** Canned JSON responses, e.g. an empty patient list or a model that is not loaded. */
  mockRoutes?: { pattern: string; status?: number; json: unknown }[];
  /** Replaces the WebSocket with one that never opens, so "Connecting..." stays on screen. */
  stubWebSocket?: boolean;
  /** Closes the live stream abnormally after this many milliseconds. */
  dropStreamMs?: number;
  /** Extra wait before the screenshot, for states driven by time rather than by the clock. */
  waitMs?: number;
  /** Clicks the first element with this text (e.g. "More detail") before the screenshot. */
  clickText?: string;
};

function arg(name: string, fallback?: string): string | undefined {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 && i + 1 < process.argv.length ? process.argv[i + 1] : fallback;
}

const planPath = arg("plan");
const outDir = arg("out", "docs/ui/capture");
const size = arg("size", "1366x768")!;
const baseUrl = arg("url", "http://127.0.0.1:8000")!;
const defaultTheme = (arg("theme", "light") as "light" | "dark");
const only = arg("only");
// --viewport-only true saves exactly the viewport (what a user sees), not the whole page.
const viewportOnly = arg("viewport-only") === "true";
// --axe true runs an axe accessibility scan on every shot (before the screenshot) and writes
// the results to <out>/axe/<name>.json. The run fails on any serious or critical violation.
const runAxe = arg("axe") === "true";

type AxeRecord = { shot: string; size: string; impact: string; id: string; help: string; nodes: number };
const axeRecords: AxeRecord[] = [];

if (!planPath) {
  console.error("capture: --plan <file.json> is required");
  process.exit(2);
}

const [width, height] = size.split("x").map(Number);
const shots = JSON.parse(await readFile(planPath, "utf8")) as Shot[];
await mkdir(outDir, { recursive: true });

async function runShot(browser: import("playwright").Browser, shot: Shot): Promise<string> {
  const context = await browser.newContext({
    viewport: { width, height },
    colorScheme: shot.theme ?? defaultTheme,
    deviceScaleFactor: 1,
  });
  const page = await context.newPage();
  for (const glob of shot.abortRoutes ?? []) {
    await page.route(glob, (route) => route.abort());
  }
  for (const glob of shot.holdRoutes ?? []) {
    await page.route(glob, () => undefined);
  }
  for (const mock of shot.mockRoutes ?? []) {
    await page.route(mock.pattern, (route) =>
      route.fulfill({ status: mock.status ?? 200, contentType: "application/json", body: JSON.stringify(mock.json) })
    );
  }
  if (shot.stubWebSocket) {
    await context.addInitScript(() => {
      class NeverOpeningSocket {
        readyState = 0;
        send() {}
        close() {}
        addEventListener() {}
        removeEventListener() {}
      }
      (window as unknown as { WebSocket: unknown }).WebSocket = NeverOpeningSocket;
    });
  }
  if (shot.dropStreamMs !== undefined) {
    const dropMs = shot.dropStreamMs;
    await page.routeWebSocket(/.*/, (ws) => {
      ws.connectToServer();
      setTimeout(() => ws.close({ code: 1011, reason: "dropped for capture" }), dropMs);
    });
  }
  // Held requests never finish, so "networkidle" would never fire; wait for the page load instead.
  await page.goto(baseUrl, { waitUntil: shot.holdRoutes ? "load" : "networkidle" });

  if (shot.view === "list") {
    await page.waitForSelector('[data-testid="patient-list"]', { timeout: 15000 }).catch(() => undefined);
  }

  if (shot.view === "add-patient") {
    const opener = page.getByRole("button", { name: /add patient/i });
    if (await opener.count()) {
      await opener.first().click();
    } else {
      await page.locator('[data-testid="add-patient-section"] summary').first().click();
    }
    await page.waitForTimeout(400);
  }

  if (shot.view === "monitor") {
    if (!shot.patient) throw new Error(`shot ${shot.name}: monitor view needs "patient"`);
    const row = page.locator('[data-testid^="patient-row-"]').filter({ hasText: shot.patient }).first();
    await row.waitFor({ timeout: 15000 });
    await row.click();
    const start = page.getByRole("button", { name: "Start Monitoring" });
    await start.waitFor({ timeout: 15000 });
    if (await start.isEnabled()) await start.click();
    const target = shot.waitSec ?? 0;
    if (target > 0) {
      await page.waitForFunction(
        (sec: number) => {
          const el = document.querySelector('[data-testid="monitor-header-clock"]');
          const text = el?.textContent?.trim() ?? "";
          if (!/^\d+(:\d{2}){1,2}$/.test(text)) return false;
          const seconds = text.split(":").map(Number).reduce((acc, p) => acc * 60 + p, 0);
          return seconds >= sec;
        },
        target,
        { timeout: (target + 60) * 1000, polling: 250 },
      );
    }
    await page.waitForTimeout(600);
  }

  if (shot.clickText) {
    await page.getByText(shot.clickText, { exact: true }).first().click();
    await page.waitForTimeout(300);
  }
  if (shot.waitMs) {
    await page.waitForTimeout(shot.waitMs);
  }

  // Layout check: no horizontal scroll, and nothing drawn past the right edge of the viewport.
  const layout = await page.evaluate(() => {
    const limit = document.documentElement.clientWidth;
    const offenders: string[] = [];
    for (const el of Array.from(document.body.querySelectorAll<HTMLElement>("*"))) {
      const rect = el.getBoundingClientRect();
      if (rect.width === 0 && rect.height === 0) continue;
      if (rect.right > limit + 1 || rect.left < -1) {
        const label = el.getAttribute("data-testid") ?? el.className?.toString().slice(0, 40) ?? el.tagName;
        offenders.push(`${el.tagName.toLowerCase()} ${label} (${Math.round(rect.left)}..${Math.round(rect.right)})`);
      }
    }
    return { scrollWidth: document.documentElement.scrollWidth, limit, offenders: offenders.slice(0, 10) };
  });
  const horizontalScroll = layout.scrollWidth > layout.limit + 1;
  if (horizontalScroll || layout.offenders.length > 0) {
    console.error(`LAYOUT ${shot.name}: scrollWidth ${layout.scrollWidth} > ${layout.limit}; past edge: ${layout.offenders.join("; ") || "none"}`);
    layoutFailures += 1;
  }

  if (runAxe) {
    // Full rule set (WCAG A/AA plus best-practice), so moderate and minor findings are listed too.
    const results = await new AxeBuilder({ page }).analyze();
    await mkdir(join(outDir, "axe"), { recursive: true });
    await writeFile(
      join(outDir, "axe", `${shot.name}-${width}x${height}.json`),
      JSON.stringify(
        {
          shot: shot.name,
          size: `${width}x${height}`,
          theme: shot.theme ?? defaultTheme,
          violations: results.violations.map((v) => ({
            id: v.id,
            impact: v.impact ?? "none",
            help: v.help,
            helpUrl: v.helpUrl,
            nodes: v.nodes.map((n) => ({ target: n.target, summary: n.failureSummary })),
          })),
          passes: results.passes.map((p) => p.id),
          incomplete: results.incomplete.map((i) => ({
            id: i.id,
            nodes: i.nodes.map((n) => ({ target: n.target, summary: n.failureSummary })),
          })),
        },
        null,
        2,
      ),
    );
    for (const v of results.violations) {
      axeRecords.push({ shot: shot.name, size: `${width}x${height}`, impact: v.impact ?? "none", id: v.id, help: v.help, nodes: v.nodes.length });
    }
  }

  const file = join(outDir, `${shot.name}.png`);
  await page.screenshot({ path: file, fullPage: !viewportOnly, animations: "disabled" });
  await context.close();
  return file;
}

const browser = await chromium.launch({ headless: true });
let failures = 0;
let layoutFailures = 0;
try {
  for (const shot of shots) {
    if (only && shot.name !== only) continue;
    try {
      const file = await runShot(browser, shot);
      console.log(`captured ${file} (${width}x${height})`);
    } catch (err) {
      failures += 1;
      console.error(`FAILED ${shot.name}: ${(err as Error).message.split("\n")[0]}`);
    }
  }
} finally {
  await browser.close();
}
if (layoutFailures > 0) console.error(`${layoutFailures} screen(s) failed the layout check`);
let blockingAxe = 0;
if (runAxe) {
  for (const r of axeRecords) {
    console.log(`AXE ${r.impact.padEnd(8)} ${r.id} (${r.nodes} node${r.nodes === 1 ? "" : "s"}) ${r.shot} ${r.size}: ${r.help}`);
    if (r.impact === "serious" || r.impact === "critical") blockingAxe += 1;
  }
  console.log(`axe: ${axeRecords.length} violation(s); ${blockingAxe} serious or critical`);
}
process.exit(failures + layoutFailures + blockingAxe > 0 ? 1 : 0);
