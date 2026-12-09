// Chart colors come from CSS custom properties (app.css), so they follow the
// light/dark scheme. The canvas code reads them through the palette store.

export const TOKENS = {
  surface: "--chart-surface",
  ink: "--chart-ink",
  ink2: "--chart-ink-2",
  grid: "--chart-grid",
  axis: "--chart-axis",
  s1: "--chart-series-1",
  s2: "--chart-series-2",
  neg: "--chart-div-neg",
  mid: "--chart-div-mid",
  pos: "--chart-div-pos",
  warning: "--chart-warning",
  wash: "--chart-warning-wash",
} as const;

export type ColorKey = keyof typeof TOKENS;
export type Colors = Record<ColorKey, string>;

export const cssVar = (k: ColorKey): string => `var(${TOKENS[k]})`;

export type Rgb = [number, number, number];
type Lab = [number, number, number];

const toLin = (c: number): number => {
  c /= 255;
  return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
};
const toSrgb = (c: number): number =>
  Math.round(
    255 * Math.min(1, Math.max(0, c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055)),
  );

export function rgbToLab(rgb: Rgb): Lab {
  const [r, g, b] = rgb.map(toLin);
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ];
}

export function labToRgb([L, a, b]: Lab): Rgb {
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return [
    toSrgb(4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s),
    toSrgb(-1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s),
    toSrgb(-0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s),
  ];
}

/** 256 RGB entries from neg through mid to pos, interpolated in OKLab. */
export function divergingLut(neg: Rgb, mid: Rgb, pos: Rgb): Uint8ClampedArray<ArrayBuffer> {
  const [n, md, p] = [neg, mid, pos].map(rgbToLab);
  const lut = new Uint8ClampedArray(256 * 3);
  for (let i = 0; i < 256; i++) {
    const t = i / 255;
    const [a, b, u] = t < 0.5 ? [n, md, t * 2] : [md, p, (t - 0.5) * 2];
    lut.set(labToRgb([0, 1, 2].map((k) => a[k] + (b[k] - a[k]) * u) as Lab), i * 3);
  }
  return lut;
}

/** LUT offset of v on a symmetric scale of +-range. */
export function lutOffset(v: number, range: number): number {
  const c = Math.max(-range, Math.min(range, v));
  return Math.round((c / range) * 127.5 + 127.5) * 3;
}
