import { describe, expect, it } from "vite-plus/test";
import { WaterfallBuffer } from "./waterfall";

describe("WaterfallBuffer", () => {
  const sc = [-2, -1, 1, 2]; // no DC subcarrier

  it("puts each value in the column of its subcarrier", () => {
    const b = new WaterfallBuffer(4);
    b.reset(sc);
    expect(b.cols).toBe(5);
    b.push(10, [1, 2, 3, 4]);
    expect([...b.row(0)].map((v) => (Number.isNaN(v) ? null : v))).toEqual([1, 2, null, 3, 4]);
    expect(b.value(2, 0)).toBeNull();
    expect(b.value(4, 0)).toEqual({ v: 4, t: 10, sc: 2 });
  });

  it("keeps the newest row first and forgets the oldest", () => {
    const b = new WaterfallBuffer(3);
    b.reset(sc);
    for (let i = 0; i < 5; i++) b.push(i, [i, i, i, i]);
    expect(b.count).toBe(3);
    expect(b.seq).toBe(5);
    expect(b.value(0, 0)?.t).toBe(4);
    expect(b.value(0, 2)?.t).toBe(2);
    expect(b.value(0, 3)).toBeNull();
    expect(b.span()).toBe(2);
  });

  it("counts resets so painters start over", () => {
    const b = new WaterfallBuffer(3);
    const gen = b.gen;
    b.reset(sc);
    expect(b.gen).toBe(gen + 1);
    expect(b.count).toBe(0);
  });
});
