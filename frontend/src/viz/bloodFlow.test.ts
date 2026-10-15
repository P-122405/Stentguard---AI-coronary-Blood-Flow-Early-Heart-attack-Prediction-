import { describe, expect, it } from "vitest";
import type { VesselGeometryPoint } from "../api/types";
import {
  FLOW_TIME_SCALE,
  PARTICLE_COUNT,
  advanceParticles,
  particleRate,
  sectionAt,
  spawnParticles,
  velocityMmPerS,
} from "./bloodFlow";

/** A straight vessel of `length` mm with radius `radiusAt(s)` at each of `n` evenly spaced points. */
function vessel(radiusAt: (s: number) => number, length = 40, n = 41): VesselGeometryPoint[] {
  return Array.from({ length: n }, (_, i) => {
    const s = i / (n - 1);
    const r = radiusAt(s);
    const x = s * length;
    return { s_frac: s, upper_x_mm: x, upper_y_mm: r, lower_x_mm: x, lower_y_mm: -r };
  });
}

const BASELINE = 2;

describe("velocityMmPerS", () => {
  it("is Q / (pi r^2) with 1 mL = 1000 mm^3", () => {
    expect(velocityMmPerS(1, 1)).toBeCloseTo(1000 / Math.PI, 6);
  });
});

describe("speed-up at the narrowing", () => {
  it("matches (r0 / r_eff)^2 for the same flow", () => {
    const narrowed = 0.5;
    const healthy = velocityMmPerS(2.8, BASELINE);
    const atNarrowing = velocityMmPerS(2.8, narrowed);
    expect(atNarrowing / healthy).toBeCloseTo((BASELINE / narrowed) ** 2, 6);
  });

  it("is read from the geometry, section by section", () => {
    const points = vessel((s) => (Math.abs(s - 0.5) < 0.1 ? 0.5 : BASELINE));
    const rateAtCentre = particleRate(2.8, sectionAt(points, 0.5), 40);
    const rateAtInlet = particleRate(2.8, sectionAt(points, 0.05), 40);
    expect(rateAtCentre / rateAtInlet).toBeCloseTo((BASELINE / 0.5) ** 2, 6);
  });
});

describe("reference vessel", () => {
  it("moves at a uniform speed along its length", () => {
    const points = vessel(() => BASELINE);
    const rates = [0.1, 0.4, 0.7, 0.9].map((s) => particleRate(2.8, sectionAt(points, s), 40));
    for (const rate of rates) expect(rate).toBeCloseTo(rates[0], 12);
  });
});

describe("time scaling", () => {
  it("is one fixed factor, so the same flow moves two vessels at comparable rates", () => {
    const points = vessel(() => BASELINE);
    const rate = particleRate(2.8, sectionAt(points, 0.5), 40);
    const unscaled = velocityMmPerS(2.8, BASELINE) / 40;
    expect(rate * FLOW_TIME_SCALE).toBeCloseTo(unscaled, 12);
  });
});

describe("particles", () => {
  it("keeps a constant count", () => {
    const particles = spawnParticles();
    expect(particles).toHaveLength(PARTICLE_COUNT);
    const points = vessel((s) => (Math.abs(s - 0.5) < 0.1 ? 0.5 : BASELINE));
    for (let i = 0; i < 500; i += 1) advanceParticles(particles, points, 2.8, 40, 1 / 60);
    expect(particles).toHaveLength(PARTICLE_COUNT);
  });

  it("stays inside the lumen and inside the length, however long it runs", () => {
    const particles = spawnParticles();
    const points = vessel((s) => (Math.abs(s - 0.5) < 0.1 ? 0.5 : BASELINE));
    for (let i = 0; i < 2000; i += 1) advanceParticles(particles, points, 2.8, 40, 1 / 30);
    for (const p of particles) {
      expect(p.s).toBeGreaterThanOrEqual(0);
      expect(p.s).toBeLessThan(1);
      expect(Math.abs(p.u)).toBeLessThanOrEqual(0.8);
    }
  });

  it("moves faster through the narrowing than at the inlet, for the same flow", () => {
    const points = vessel((s) => (Math.abs(s - 0.5) < 0.1 ? 0.5 : BASELINE));
    const particles = [
      { s: 0.1, u: 0 },
      { s: 0.5, u: 0 },
    ];
    const before = particles.map((p) => p.s);
    // A short step, so neither particle leaves its own section during the comparison.
    advanceParticles(particles, points, 2.8, 40, 0.001);
    const inlet = particles[0].s - before[0];
    const throat = particles[1].s - before[1];
    expect(throat / inlet).toBeCloseTo((BASELINE / 0.5) ** 2, 2);
  });

  it("does not move when the flow is zero", () => {
    const points = vessel(() => BASELINE);
    const particles = [{ s: 0.3, u: 0.2 }];
    advanceParticles(particles, points, 0, 40, 1);
    expect(particles[0].s).toBeCloseTo(0.3, 12);
  });
});
