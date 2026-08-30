/**
 * Phase 6 Step 7, Section 11: structural safeguards proving the
 * frontend stays within its allowed boundary. These check the real
 * source files on disk (not just component behavior in isolation),
 * so a future change that reintroduces a forbidden pattern fails
 * immediately here rather than only being caught by chance.
 *
 * Scoped precisely to `api/client.ts` -- the single, already-
 * established boundary through which every real HTTP call in this
 * codebase is made (Step 2's own module docstring: "Every function
 * here wraps exactly one already-implemented backend route") -- rather
 * than grepping every file for these substrings, which would flag
 * legitimate doc comments *explaining* why a call is deliberately
 * absent (e.g. `MLPredictionPanel.tsx`'s own docstring on why it
 * never calls `/ml/predict`) as if they were the call itself.
 * Component-level behavioral proof that `VesselCanvas`/`MetricsPanel`/
 * `MLPredictionPanel` never touch `fetch`/`WebSocket` at all lives in
 * each of their own test files (throwing stubs).
 *
 * Reads the file via Vite's `?raw` import (declared by `vite/client`,
 * already referenced in `vite-env.d.ts`) rather than Node's `fs` --
 * this project's `tsconfig.json` targets browser-only libs (no
 * `@types/node`), and adding it just for this one test would be an
 * unnecessary new dependency.
 */
import { describe, expect, it } from "vitest";

import CLIENT_SOURCE from "./api/client.ts?raw";

describe("frontend scope safeguards (Section 11)", () => {
  it("the API client never targets a model artifact path or file", () => {
    expect(CLIENT_SOURCE).not.toMatch(/\.joblib/);
    expect(CLIENT_SOURCE).not.toMatch(/models\//);
  });

  it("the API client never targets a dataset artifact path or file", () => {
    expect(CLIENT_SOURCE).not.toMatch(/\.parquet/);
    expect(CLIENT_SOURCE).not.toMatch(/stentguard_datasets/);
    expect(CLIENT_SOURCE).not.toMatch(/\/datasets\/[^"'`]/); // GET /datasets itself is fine; a sub-path is not
  });

  it("the API client never calls POST /ml/predict (the WebSocket stream's ml_prediction is the sole authoritative source)", () => {
    expect(CLIENT_SOURCE).not.toMatch(/\/ml\/predict/);
  });

  it("the API client implements no training, refitting, or model-selection functionality", () => {
    expect(CLIENT_SOURCE).not.toMatch(/\.fit\(/);
    expect(CLIENT_SOURCE).not.toMatch(/\bretrain\b/i);
    expect(CLIENT_SOURCE).not.toMatch(/train_baseline/);
    expect(CLIENT_SOURCE).not.toMatch(/selectModel|model_selection/i);
  });

  it("the API client contains no hard-coded secret, API key, or bearer token", () => {
    expect(CLIENT_SOURCE).not.toMatch(/api[_-]?key\s*[:=]\s*["'][^"']+["']/i);
    expect(CLIENT_SOURCE).not.toMatch(/Bearer [A-Za-z0-9._-]{10,}/);
    expect(CLIENT_SOURCE).not.toMatch(/password\s*[:=]\s*["'][^"']+["']/i);
  });

  it("the only ML-related endpoints the client calls are the already-existing, read-only GET /ml/models", () => {
    const mlReferences = new Set(CLIENT_SOURCE.match(/\/ml\/[a-z]+/g) ?? []);
    expect(Array.from(mlReferences)).toEqual(["/ml/models"]);
  });
});
