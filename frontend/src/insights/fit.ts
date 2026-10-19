/**
 * A least-squares straight line through (time, value) points, used by the insight rules to ask two
 * questions: how fast is something changing, and is the change steady (a straight line fits well)?
 */
export interface LineFit {
  /** Change per unit of time (the unit of the input times). */
  slope: number;
  /** Share of the variation the line explains, 0 to 1. 1 for a perfectly straight line, and for a flat one. */
  r2: number;
  /** Time spanned by the points. */
  spanS: number;
}

/** A least-squares fit, or `null` with fewer than two points or no spread in time. */
export function linearFit(points: ReadonlyArray<{ t: number; v: number }>): LineFit | null {
  const n = points.length;
  if (n < 2) return null;
  let meanT = 0;
  let meanV = 0;
  let minT = Number.POSITIVE_INFINITY;
  let maxT = Number.NEGATIVE_INFINITY;
  for (const p of points) {
    meanT += p.t;
    meanV += p.v;
    if (p.t < minT) minT = p.t;
    if (p.t > maxT) maxT = p.t;
  }
  meanT /= n;
  meanV /= n;
  let sxx = 0;
  let sxy = 0;
  let syy = 0;
  for (const p of points) {
    const dt = p.t - meanT;
    const dv = p.v - meanV;
    sxx += dt * dt;
    sxy += dt * dv;
    syy += dv * dv;
  }
  if (sxx === 0) return null;
  return {
    slope: sxy / sxx,
    r2: syy === 0 ? 1 : (sxy * sxy) / (sxx * syy),
    spanS: maxT - minT,
  };
}
