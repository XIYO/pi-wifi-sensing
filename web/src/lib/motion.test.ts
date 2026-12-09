import { describe, expect, it } from "vite-plus/test";
import { motionSeries, pushMotion } from "./motion";
import type { MotionPoint } from "./types";

const pt = (t: number, r: number | null, m = false): MotionPoint => ({ t, r, m });

describe("motionSeries", () => {
  it("measures time back from the newest point", () => {
    const s = motionSeries([pt(100, 1), pt(101, 1.2), pt(103, 0.9)]);
    expect(s.xs).toEqual([-3, -2, 0]);
    expect(s.v).toEqual([1, 1.2, 0.9]);
  });
  it("turns runs of motion into bands, an open run ends now", () => {
    const s = motionSeries([
      pt(0, 1),
      pt(1, 5, true),
      pt(2, 6, true),
      pt(3, 1),
      pt(4, 4, true),
      pt(5, 4, true),
    ]);
    expect(s.bands).toEqual([
      [-4, -2],
      [-1, 0],
    ]);
  });
});

describe("pushMotion", () => {
  it("keeps at most ten points per second", () => {
    const pts: MotionPoint[] = [];
    for (let i = 0; i < 100; i++) pushMotion(pts, pt(i * 0.02, 1), 60);
    expect(pts.length).toBeLessThanOrEqual(20);
    for (let i = 1; i < pts.length; i++) expect(pts[i].t - pts[i - 1].t).toBeGreaterThan(0.099);
  });
  it("drops points older than span + 5 seconds", () => {
    const pts: MotionPoint[] = [];
    for (let t = 0; t <= 100; t++) pushMotion(pts, pt(t, 1), 60);
    expect(pts[0].t).toBe(35);
    expect(pts.at(-1)!.t).toBe(100);
  });
});
