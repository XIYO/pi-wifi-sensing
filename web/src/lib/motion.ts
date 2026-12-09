import type { MotionPoint } from "./types";

export interface MotionSeries {
  /** seconds relative to the newest point (<= 0) */
  xs: number[];
  v: (number | null)[];
  /** [start, end] of the motion periods, in the same relative seconds */
  bands: [number, number][];
  pts: MotionPoint[];
}

export function motionSeries(pts: MotionPoint[]): MotionSeries {
  const tNow = pts.length ? pts[pts.length - 1].t : 0;
  const xs = pts.map((p) => p.t - tNow);
  const v = pts.map((p) => p.r);
  const bands: [number, number][] = [];
  let start: number | null = null;
  pts.forEach((p, i) => {
    if (p.m && start === null) start = xs[i];
    if (!p.m && start !== null) {
      bands.push([start, xs[i]]);
      start = null;
    }
  });
  if (start !== null) bands.push([start, 0]);
  return { xs, v, bands, pts };
}

/** Appends at most 10 points per second and keeps span + 5 seconds. */
export function pushMotion(pts: MotionPoint[], p: MotionPoint, span: number): void {
  const last = pts[pts.length - 1];
  if (!last || p.t - last.t >= 0.1) pts.push(p);
  let drop = 0;
  while (drop < pts.length && p.t - pts[drop].t > span + 5) drop++;
  if (drop) pts.splice(0, drop);
}
