/**
 * Ticks for a pixel width: the smallest 1-2-5 step whose labels (about 44 px
 * each, "-120" plus spacing) all fit.
 */
export function fitTicks(lo: number, hi: number, pw: number): number[] {
  if (!(hi > lo)) return [lo];
  const most = Math.max(2, Math.floor(pw / 44));
  for (let mag = 1; mag < 1e6; mag *= 10) {
    for (const k of [1, 2, 5]) {
      const step = k * mag;
      const a = Math.ceil(lo / step);
      const b = Math.floor(hi / step);
      if (b - a + 1 <= most) {
        const out: number[] = [];
        for (let i = a; i <= b; i++) out.push(i * step);
        return out;
      }
    }
  }
  return [lo, hi];
}

/** About n round ticks covering lo..hi. */
export function niceTicks(lo: number, hi: number, n: number): number[] {
  const span = hi - lo;
  if (!(span > 0)) return [lo];
  const raw = span / n;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const e = raw / mag;
  const step = (e >= 7.5 ? 10 : e >= 3.5 ? 5 : e >= 1.5 ? 2 : 1) * mag;
  const out: number[] = [];
  for (let v = Math.ceil(lo / step - 1e-9) * step; v <= hi + step * 1e-9; v += step) {
    out.push(+v.toFixed(9));
  }
  return out;
}

/** Index of the value closest to x in an ascending array, or null if empty. */
export function nearest(xs: ArrayLike<number>, x: number): number | null {
  let lo = 0;
  let hi = xs.length - 1;
  if (hi < 0) return null;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (xs[mid] < x) lo = mid;
    else hi = mid;
  }
  return Math.abs(xs[lo] - x) <= Math.abs(xs[hi] - x) ? lo : hi;
}
