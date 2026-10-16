/**
 * Screenshots and accessibility scan for the ward view (Playwright, Chromium).
 *
 * Runs against the backend on http://127.0.0.1:8000, which serves the built frontend.
 * The ward is stopped first so every run starts from the same state.
 *
 * Usage (from the repository root, after `npm run build` in frontend/; --wait 30 lets the ward run for 30 s first):
 *
 *     node scripts/ui/ward-capture.ts --size 1920x1080 --out docs/ui/progress/ward/1920x1080
 *     node scripts/ui/ward-capture.ts --size 1366x768 --out docs/ui/progress/ward/1366x768 --theme dark
 *
 * Shots, in order: 01-ward-stopped, 02-ward-started (alarms raised at start),
 * 03-after-acknowledging, 04-attached-patient (a tile opened from the ward).
 * Every shot runs an axe scan first; the run exits 1 on any serious or critical violation.
 */
import { createRequire } from "node:module";
import { mkdir, writeFile } from "node:fs/promises";
import { join } from "node:path";

const require = createRequire(new URL("../../frontend/package.json", import.meta.url));
const { chromium } = require("playwright");
const { AxeBuilder } = require("@axe-core/playwright");

function arg(name: string, fallback: string): string {
  const i = process.argv.indexOf(`--${name}`);
  return i >= 0 && i + 1 < process.argv.length ? process.argv[i + 1] : fallback;
}

const size = arg("size", "1920x1080");
const outDir = arg("out", "docs/ui/progress/ward");
const theme = arg("theme", "light") as "light" | "dark";
const baseUrl = arg("url", "http://127.0.0.1:8000");
const [width, height] = size.split("x").map(Number);
// Seconds to let the ward run before the first shot (about 30 s shows every seeded state).
const startWaitMs = Number(arg("wait", "1.5")) * 1000;

type AxeRecord = { shot: string; impact: string; id: string; help: string; nodes: number };
const axeRecords: AxeRecord[] = [];

async function shot(page: import("playwright").Page, name: string) {
  const results = await new AxeBuilder({ page }).analyze();
  for (const v of results.violations) {
    axeRecords.push({ shot: name, impact: v.impact ?? "unknown", id: v.id, help: v.help, nodes: v.nodes.length });
  }
  await page.screenshot({ path: join(outDir, `${name}.png`), fullPage: false });
  console.log(`shot ${name}`);
}

async function main() {
  await mkdir(outDir, { recursive: true });
  // Start from a stopped ward so each run is the same.
  await fetch(`${baseUrl}/ward/stop`, { method: "POST" });

  const browser = await chromium.launch();
  const context = await browser.newContext({
    viewport: { width, height },
    colorScheme: theme === "dark" ? "dark" : "light",
  });
  const page = await context.newPage();
  await page.goto(baseUrl, { waitUntil: "networkidle" });

  await page.getByTestId("nav-ward").click();
  await page.getByTestId("ward-view").waitFor();
  await shot(page, "01-ward-stopped");

  await page.getByTestId("ward-start").click();
  await page.getByTestId("ward-grid").waitFor({ timeout: 20000 });
  await page.getByTestId("ward-alarm-bar").locator(".ward-alarm").first().waitFor({ timeout: 20000 });
  await page.waitForTimeout(startWaitMs);
  await shot(page, "02-ward-started");

  await page.getByRole("button", { name: /Acknowledge critical alarm/ }).click();
  await page.waitForTimeout(1500);
  await shot(page, "03-after-acknowledging");

  await page.getByTestId("ward-grid").getByRole("button").first().click();
  await page.getByTestId("monitor-header-ward-note").waitFor({ timeout: 20000 });
  await page.waitForTimeout(2500);
  await shot(page, "04-attached-patient");

  await browser.close();
  await writeFile(join(outDir, "axe.json"), JSON.stringify(axeRecords, null, 2));
  const serious = axeRecords.filter((r) => r.impact === "serious" || r.impact === "critical");
  console.log(`axe: ${axeRecords.length} violations recorded, ${serious.length} serious or critical`);
  if (serious.length > 0) {
    console.error(JSON.stringify(serious, null, 2));
    process.exit(1);
  }
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
