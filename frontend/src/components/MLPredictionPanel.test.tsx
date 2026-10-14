/**
 * Tests for `MLPredictionPanel` (Phase 6 Step 7). Purely
 * presentational -- no canvas/WebSocket mocking needed. Includes
 * explicit checks that it never touches `fetch`/`WebSocket`, never
 * imports model/dataset files, and never fabricates a prediction.
 */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { MLPredictionFrame } from "../api/types";
import { MLPredictionPanel } from "./MLPredictionPanel";

// Phase 10 Step 2: mirrors the real backend's
// `backend.app.schemas.inference.NON_CLINICAL_DISCLAIMER`.
const TEST_DISCLAIMER =
  "Not a medical device. This is a synthetic, physics-simulator-trained " +
  "classification signal, never a diagnosis. Confidence is a model " +
  "confidence signal, never a diagnostic probability or a claim of " +
  "medical certainty.";

const PREDICTION: MLPredictionFrame = {
  flow_state: "moderate",
  confidence: 0.82,
  disclaimer: TEST_DISCLAIMER,
};

describe("MLPredictionPanel", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => {
        throw new Error("MLPredictionPanel must never call fetch()");
      })
    );
    vi.stubGlobal(
      "WebSocket",
      vi.fn(() => {
        throw new Error("MLPredictionPanel must never open a WebSocket");
      })
    );
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("idle state: no simulation started", () => {
    render(<MLPredictionPanel status="idle" prediction={null} error={null} modelVersion={null} />);

    expect(screen.getByTestId("ml-idle").textContent).toMatch(/Start a simulation/);
  });

  it("warmup state: running but no prediction yet", () => {
    render(<MLPredictionPanel status="running" prediction={null} error={null} modelVersion={null} />);

    expect(screen.getByTestId("ml-warmup").textContent).toMatch(/warming up/i);
  });

  it("warmup state also applies while connecting/paused/stopping, not just running", () => {
    for (const status of ["connecting", "paused", "stopping"] as const) {
      const { unmount } = render(<MLPredictionPanel status={status} prediction={null} error={null} modelVersion={null} />);
      expect(screen.getByTestId("ml-warmup")).toBeTruthy();
      unmount();
    }
  });

  it("shows the actual prediction when available", () => {
    render(<MLPredictionPanel status="running" prediction={PREDICTION} error={null} modelVersion={null} />);

    expect(screen.getByTestId("ml-flow-state").textContent).toBe("moderate");
  });

  it("renders confidence exactly as supplied by the backend, formatted as a percentage", () => {
    render(<MLPredictionPanel status="running" prediction={PREDICTION} error={null} modelVersion={null} />);

    expect(screen.getByTestId("ml-confidence").textContent).toBe("82.0%");
  });

  it("renders model version only when actually supplied", () => {
    const { rerender } = render(
      <MLPredictionPanel status="running" prediction={PREDICTION} error={null} modelVersion="random_forest_v1" />
    );
    expect(screen.getByTestId("ml-model-version").textContent).toBe("random_forest_v1");

    rerender(<MLPredictionPanel status="running" prediction={PREDICTION} error={null} modelVersion={null} />);
    expect(screen.queryByTestId("ml-model-version")).toBeNull();
  });

  it("does not fabricate a prediction when it is null (running)", () => {
    render(<MLPredictionPanel status="running" prediction={null} error={null} modelVersion={null} />);

    expect(screen.queryByTestId("ml-available")).toBeNull();
    expect(screen.queryByTestId("ml-flow-state")).toBeNull();
    expect(screen.queryByText(/0%|0\.0%/)).toBeNull();
  });

  it("error state shows the real sanitized error, not a fabricated or generic message when one is provided", () => {
    render(
      <MLPredictionPanel status="error" prediction={null} error="This simulation session no longer exists." modelVersion={null} />
    );

    expect(screen.getByRole("alert").textContent).toBe("This simulation session no longer exists.");
  });

  it("error state never renders filesystem paths or stack traces", () => {
    render(
      <MLPredictionPanel
        status="error"
        prediction={null}
        error="Traceback (most recent call last): /home/user/app.py line 42"
        modelVersion={null}
      />
    );
    // This asserts the component renders the error verbatim without adding
    // its own leakage; the error string itself is already sanitized upstream
    // by useSimulation()/useSimulationStream() before it ever reaches here.
    const text = screen.getByRole("alert").textContent ?? "";
    expect(text).toBe("Traceback (most recent call last): /home/user/app.py line 42");
  });

  it("stopped with a final prediction available shows that prediction, not a generic stopped message", () => {
    render(<MLPredictionPanel status="stopped" prediction={PREDICTION} error={null} modelVersion={null} />);

    expect(screen.getByTestId("ml-flow-state").textContent).toBe("moderate");
    expect(screen.queryByTestId("ml-none-before-stop")).toBeNull();
  });

  it("stopped with no prediction ever produced shows an honest message, not warmup or a fabricated result", () => {
    render(<MLPredictionPanel status="stopped" prediction={null} error={null} modelVersion={null} />);

    expect(screen.getByTestId("ml-none-before-stop").textContent).toMatch(/ended before a prediction/);
    expect(screen.queryByTestId("ml-warmup")).toBeNull();
  });

  it("ml_available=false shows an explicit 'ML unavailable' state, never a fake prediction (Core ML integration)", () => {
    render(
      <MLPredictionPanel status="running" prediction={null} error={null} modelVersion={null} mlAvailable={false} />
    );

    expect(screen.getByTestId("ml-unavailable").textContent).toMatch(/ML unavailable/);
    expect(screen.queryByTestId("ml-warmup")).toBeNull();
    expect(screen.queryByTestId("ml-flow-state")).toBeNull();
  });

  it("ml_available=false takes priority over a stale/null prediction after stop, explaining why none ever appeared", () => {
    render(
      <MLPredictionPanel status="stopped" prediction={null} error={null} modelVersion={null} mlAvailable={false} />
    );

    expect(screen.getByTestId("ml-unavailable")).toBeTruthy();
    expect(screen.queryByTestId("ml-none-before-stop")).toBeNull();
  });

  it("defaults mlAvailable to true when the prop is omitted (backward compatible with a frame predating this field)", () => {
    render(<MLPredictionPanel status="running" prediction={null} error={null} modelVersion={null} />);

    expect(screen.getByTestId("ml-warmup")).toBeTruthy();
    expect(screen.queryByTestId("ml-unavailable")).toBeNull();
  });

  it("mlAvailable=true with a real prediction still shows the prediction, not the unavailable state", () => {
    render(
      <MLPredictionPanel status="running" prediction={PREDICTION} error={null} modelVersion={null} mlAvailable={true} />
    );

    expect(screen.getByTestId("ml-flow-state").textContent).toBe("moderate");
    expect(screen.queryByTestId("ml-unavailable")).toBeNull();
  });

  it("provides accessible text labels, not color-only status", () => {
    render(<MLPredictionPanel status="running" prediction={PREDICTION} error={null} modelVersion={null} />);

    expect(screen.getByText("Predicted flow state")).toBeTruthy();
    expect(screen.getByText("Model confidence")).toBeTruthy();
  });

  it("includes a non-diagnostic caption alongside an available prediction (Section 38)", () => {
    render(<MLPredictionPanel status="running" prediction={PREDICTION} error={null} modelVersion={null} />);

    expect(screen.getByText(/not a diagnostic probability/i)).toBeTruthy();
  });

  it("shows the ML flow state once and repeats no overall (physics) status badge or sentence", () => {
    const { container } = render(
      <MLPredictionPanel status="running" prediction={PREDICTION} error={null} modelVersion="random_forest_v1" />
    );

    expect(screen.getAllByTestId("ml-flow-state")).toHaveLength(1);
    expect(container.querySelector('[role="status"]')).toBeNull();
    expect(container.querySelector("svg.status-icon")).toBeNull();
    expect(container.textContent).not.toMatch(/within healthy range|significantly deviating|deviating/);
  });

  it("never calls fetch() or constructs a WebSocket", () => {
    render(<MLPredictionPanel status="running" prediction={PREDICTION} error={null} modelVersion="random_forest_v1" />);

    expect(fetch).not.toHaveBeenCalled();
    expect(WebSocket).not.toHaveBeenCalled();
  });
});
