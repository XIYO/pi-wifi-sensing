import { describe, expect, it } from "vite-plus/test";
import { timeAxis } from "./timeaxis";

const T = 1796700000;

describe("timeAxis", () => {
  it("keeps the ticks inside the range, one step apart", () => {
    for (const [span, pw] of [
      [3600, 800],
      [6 * 3600, 600],
      [86400, 1000],
      [7 * 86400, 1200],
    ]) {
      const a = timeAxis(T, T + span, pw);
      expect(a.ticks.length).toBeGreaterThan(1);
      expect(a.ticks.length).toBeLessThanOrEqual(Math.floor(pw / 90));
      expect(a.ticks[0]).toBeGreaterThanOrEqual(T);
      expect(a.ticks.at(-1)!).toBeLessThanOrEqual(T + span);
      for (let i = 1; i < a.ticks.length; i++) expect(a.ticks[i] - a.ticks[i - 1]).toBe(a.step);
    }
  });

  it("puts the ticks on round local times", () => {
    const a = timeAxis(T, T + 3600, 800);
    expect(a.step).toBe(600);
    for (const t of a.ticks) expect(new Date(t * 1000).getMinutes() % 10).toBe(0);
  });

  it("uses wider steps for longer ranges", () => {
    expect(timeAxis(T, T + 86400, 1000).step).toBe(3 * 3600);
    expect(timeAxis(T, T + 7 * 86400, 1200).step).toBe(86400);
    expect(timeAxis(T, T + 7 * 86400, 1800).step).toBe(12 * 3600);
  });
});
