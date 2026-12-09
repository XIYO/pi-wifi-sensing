import { describe, expect, it } from "vite-plus/test";
import { divergingLut, labToRgb, lutOffset, rgbToLab, type Rgb } from "./colors";

describe("OKLab conversion", () => {
  it("round-trips sRGB colors", () => {
    for (const c of [
      [37, 125, 224],
      [236, 70, 71],
      [239, 239, 239],
      [0, 0, 0],
    ] as Rgb[]) {
      expect(labToRgb(rgbToLab(c))).toEqual(c);
    }
  });
});

describe("divergingLut", () => {
  const neg: Rgb = [37, 125, 224];
  const mid: Rgb = [239, 239, 239];
  const pos: Rgb = [236, 70, 71];
  const lut = divergingLut(neg, mid, pos);
  const at = (i: number) => Array.from(lut.slice(i * 3, i * 3 + 3));

  it("starts and ends at the end colors", () => {
    expect(at(0)).toEqual(neg);
    expect(at(255)).toEqual(pos);
  });
  it("maps 0 to the middle of the scale and clamps the ends", () => {
    expect(lutOffset(0, 3)).toBe(128 * 3);
    expect(lutOffset(-10, 3)).toBe(0);
    expect(lutOffset(10, 3)).toBe(255 * 3);
  });
});
