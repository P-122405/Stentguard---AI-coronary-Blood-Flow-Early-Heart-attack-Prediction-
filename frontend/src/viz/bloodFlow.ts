/**
 * Blood-flow animation model for the vessel views (pure functions, no DOM).
 *
 * The backend model is 0D: each stream frame gives the flow Q (mL/s) and the
 * vessel's real geometry along its length. Under conservation of mass the mean
 * speed of the cross-section at position x is v(x) = Q / (pi * r(x)^2). That is
 * the only speed used here: no velocity profile, turbulence or recirculation is
 * invented. Time is slowed by one fixed factor for both vessels, so the two
 * animations are directly comparable.
 */
import type { VesselGeometryPoint } from "../api/types";

/** Animation time runs this many times slower than simulated time. */
export const FLOW_TIME_SCALE = 10;

/** Particles per vessel: constant count, so the animation stays bounded. */
export const PARTICLE_COUNT = 160;

/** Lateral reach of a particle, as a fraction of the local radius, so it stays inside the wall. */
const MAX_LATERAL = 0.8;

export interface Section {
  /** Centreline position along the length, mm. */
  xMm: number;
  /** Centreline height, mm. */
  yMm: number;
  /** Local lumen radius, mm. */
  radiusMm: number;
}

export interface Particle {
  /** Fraction of the vessel length, in [0, 1). */
  s: number;
  /** Lateral position as a fraction of the local radius, in [-MAX_LATERAL, MAX_LATERAL]. */
  u: number;
}

/** Mean cross-section speed, mm/s, from flow in mL/s and radius in mm (1 mL = 1000 mm^3). */
export function velocityMmPerS(flowMlPerS: number, radiusMm: number): number {
  const area = Math.PI * radiusMm * radiusMm;
  return (flowMlPerS * 1000) / area;
}

/**
 * The section at fraction `s` along the vessel, by linear interpolation between
 * the real backend points. Nothing is extrapolated outside the first and last point.
 */
export function sectionAt(points: readonly VesselGeometryPoint[], s: number): Section {
  const first = points[0];
  const last = points[points.length - 1];
  if (s <= first.s_frac) return sectionFromPoint(first);
  if (s >= last.s_frac) return sectionFromPoint(last);
  let i = 0;
  while (i < points.length - 2 && points[i + 1].s_frac < s) i += 1;
  const a = points[i];
  const b = points[i + 1];
  const span = b.s_frac - a.s_frac || 1;
  const t = (s - a.s_frac) / span;
  return sectionFromPoint({
    s_frac: s,
    upper_x_mm: a.upper_x_mm + (b.upper_x_mm - a.upper_x_mm) * t,
    upper_y_mm: a.upper_y_mm + (b.upper_y_mm - a.upper_y_mm) * t,
    lower_x_mm: a.lower_x_mm + (b.lower_x_mm - a.lower_x_mm) * t,
    lower_y_mm: a.lower_y_mm + (b.lower_y_mm - a.lower_y_mm) * t,
  });
}

function sectionFromPoint(p: VesselGeometryPoint): Section {
  return {
    xMm: (p.upper_x_mm + p.lower_x_mm) / 2,
    yMm: (p.upper_y_mm + p.lower_y_mm) / 2,
    radiusMm: Math.abs(p.upper_y_mm - p.lower_y_mm) / 2,
  };
}

/** Particle speed, as a fraction of the vessel length per animated second. */
export function particleRate(flowMlPerS: number, section: Section, lengthMm: number): number {
  return velocityMmPerS(flowMlPerS, Math.max(section.radiusMm, 1e-6)) / FLOW_TIME_SCALE / lengthMm;
}

/**
 * Evenly spaced particles along the vessel, at the lateral centre-line offsets
 * given by `lateralAt` (a deterministic pattern, so the layout is reproducible).
 */
export function spawnParticles(count: number = PARTICLE_COUNT): Particle[] {
  const particles: Particle[] = [];
  for (let k = 0; k < count; k += 1) {
    particles.push({
      s: (k + 0.5) / count,
      u: lateralAt(k),
    });
  }
  return particles;
}

/** Deterministic lateral offset in [-MAX_LATERAL, MAX_LATERAL] for particle k. */
export function lateralAt(k: number): number {
  const phase = ((k * 0.618034) % 1) * 2 - 1;
  return phase * MAX_LATERAL;
}

/**
 * Advances every particle by `dtSeconds` of real time at the current flow. A particle
 * that leaves the distal end re-enters at the proximal end, so the count stays fixed.
 * Speed follows the local area, so the narrowing is where particles move fastest.
 */
export function advanceParticles(
  particles: Particle[],
  points: readonly VesselGeometryPoint[],
  flowMlPerS: number,
  lengthMm: number,
  dtSeconds: number
): void {
  for (let k = 0; k < particles.length; k += 1) {
    const p = particles[k];
    const rate = particleRate(flowMlPerS, sectionAt(points, p.s), lengthMm);
    let s = p.s + rate * dtSeconds;
    if (s >= 1) {
      s -= Math.floor(s);
      p.u = lateralAt(k + Math.floor(s * 997));
    }
    p.s = s;
  }
}

/** Pixel-space point for a particle, using the same transform as the vessel walls. */
export function particlePoint(
  particle: Particle,
  points: readonly VesselGeometryPoint[],
  toPixels: (xMm: number, yMm: number) => [number, number]
): [number, number] {
  const section = sectionAt(points, particle.s);
  return toPixels(section.xMm, section.yMm + particle.u * section.radiusMm);
}
