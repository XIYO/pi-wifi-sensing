import { describe, expect, it } from "vite-plus/test";
import { fitTicks, nearest, niceTicks } from "./ticks";

describe("fitTicks", () => {
  it("uses the smallest 1-2-5 step whose labels fit", () => {
    expect(fitTicks(-26, 26, 250)).toEqual([-20, -10, 0, 10, 20]);
    expect(fitTicks(-26, 26, 600)).toEqual([-25, -20, -15, -10, -5, 0, 5, 10, 15, 20, 25]);
    expect(fitTicks(-122, 122, 1000)).toEqual([
      -120, -100, -80, -60, -40, -20, 0, 20, 40, 60, 80, 100, 120,
    ]);
  });
  it("never puts more labels than about one per 44 px", () => {
    for (const pw of [100, 250, 400, 900]) {
      expect(fitTicks(-122, 122, pw).length).toBeLessThanOrEqual(Math.max(2, Math.floor(pw / 44)));
    }
  });
  it("returns the start of an empty range", () => {
    expect(fitTicks(3, 3, 500)).toEqual([3]);
  });
});

describe("niceTicks", () => {
  it("covers the range with round steps", () => {
    expect(niceTicks(0, 4, 4)).toEqual([0, 1, 2, 3, 4]);
    expect(niceTicks(0, 13, 4)).toEqual([0, 2, 4, 6, 8, 10, 12]);
    expect(niceTicks(0, 20, 4)).toEqual([0, 5, 10, 15, 20]);
    expect(niceTicks(0, 30, 4)).toEqual([0, 10, 20, 30]);
    expect(niceTicks(-15, 5, 4)).toEqual([-15, -10, -5, 0, 5]);
  });
});

describe("nearest", () => {
  const xs = [-26, -25, -1, 1, 25, 26];
  it("finds the closest value of an ascending array", () => {
    expect(nearest(xs, -30)).toBe(0);
    expect(nearest(xs, 0.2)).toBe(3);
    expect(nearest(xs, -0.2)).toBe(2);
    expect(nearest(xs, 100)).toBe(5);
  });
  it("returns null for no values", () => {
    expect(nearest([], 1)).toBeNull();
  });
});
