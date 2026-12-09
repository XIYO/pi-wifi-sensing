import type { ColorKey, Colors } from "./colors";

export const MARGIN = { l: 48, r: 14, t: 10, b: 24 };
export type Margin = typeof MARGIN;

export interface LineSeries {
  v: ArrayLike<number | null>;
  color: ColorKey;
}

export interface ChartSpec {
  x0: number;
  x1: number;
  y0: number;
  y1: number;
  xs: ArrayLike<number>;
  series: LineSeries[];
  /** fixed ticks, or ticks for the plot width in pixels */
  xTicks: number[] | ((pw: number) => number[]);
  xFmt: (t: number) => string;
  yTicks: number[];
  yFmt: (t: number) => string;
  /** the line breaks where neighbouring x values are further apart than this */
  gap?: number;
  /** dashed reference line (threshold) and its label */
  ref?: number | null;
  refLabel?: string;
  /** shaded x ranges (motion periods) */
  bands?: [number, number][];
  hover?: number | null;
}

export interface Geom {
  m: Margin;
  pw: number;
  ph: number;
  X: (x: number) => number;
  Y: (y: number) => number;
  /** x value at a pixel offset from the canvas' left edge */
  invX: (px: number) => number;
}

/** Sizes the backing store to the CSS size and device pixel ratio, then clears. */
export function prep(cv: HTMLCanvasElement, font: string) {
  const dpr = window.devicePixelRatio || 1;
  const w = cv.clientWidth;
  const h = cv.clientHeight;
  const W = Math.max(1, Math.round(w * dpr));
  const H = Math.max(1, Math.round(h * dpr));
  if (cv.width !== W || cv.height !== H) {
    cv.width = W;
    cv.height = H;
  }
  const ctx = cv.getContext("2d")!;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  ctx.font = font;
  return { ctx, w, h };
}

export function hline(
  ctx: CanvasRenderingContext2D,
  x0: number,
  x1: number,
  y: number,
  color: string,
) {
  ctx.strokeStyle = color;
  ctx.beginPath();
  ctx.moveTo(x0, y);
  ctx.lineTo(x1, y);
  ctx.stroke();
}

export function drawLines(cv: HTMLCanvasElement, o: ChartSpec, C: Colors, font: string): Geom {
  const { ctx, w, h } = prep(cv, font);
  const m = MARGIN;
  const pw = Math.max(10, w - m.l - m.r);
  const ph = Math.max(10, h - m.t - m.b);
  const sx = o.x1 - o.x0 || 1;
  const sy = o.y1 - o.y0 || 1;
  const X = (x: number) => m.l + ((x - o.x0) / sx) * pw;
  const Y = (y: number) => m.t + (1 - (Math.min(o.y1, Math.max(o.y0, y)) - o.y0) / sy) * ph;
  const invX = (px: number) => o.x0 + ((px - m.l) / pw) * sx;

  if (o.bands) {
    ctx.fillStyle = C.wash;
    for (const [a, b] of o.bands) {
      const xa = Math.max(m.l, X(a));
      const xb = Math.min(m.l + pw, X(b));
      if (xb > xa - 1) ctx.fillRect(xa, m.t, Math.max(2, xb - xa), ph);
    }
  }
  ctx.lineWidth = 1;
  ctx.textAlign = "right";
  ctx.textBaseline = "middle";
  ctx.fillStyle = C.ink2;
  for (const t of o.yTicks) {
    const y = Math.round(Y(t)) + 0.5;
    hline(ctx, m.l, m.l + pw, y, C.grid);
    ctx.fillText(o.yFmt(t), m.l - 8, y);
  }
  hline(ctx, m.l, m.l + pw, Math.round(m.t + ph) + 0.5, C.axis);
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  for (const t of typeof o.xTicks === "function" ? o.xTicks(pw) : o.xTicks) {
    const x = X(t);
    if (x >= m.l - 1 && x <= m.l + pw + 1) ctx.fillText(o.xFmt(t), x, m.t + ph + 6);
  }
  const refY = o.ref != null && o.ref <= o.y1 ? Math.round(Y(o.ref)) + 0.5 : null;
  if (refY != null) {
    ctx.save();
    ctx.setLineDash([4, 4]);
    hline(ctx, m.l, m.l + pw, refY, C.ink2);
    ctx.restore();
  }
  ctx.lineJoin = "round";
  ctx.lineCap = "round";
  ctx.lineWidth = 2;
  for (const s of o.series) {
    ctx.strokeStyle = C[s.color];
    ctx.beginPath();
    let pen = false;
    let px = 0;
    for (let i = 0; i < o.xs.length; i++) {
      const v = s.v[i];
      if (v == null || Number.isNaN(v)) {
        pen = false;
        continue;
      }
      const x = o.xs[i];
      if (pen && o.gap && x - px > o.gap) pen = false;
      if (pen) ctx.lineTo(X(x), Y(v));
      else ctx.moveTo(X(x), Y(v));
      pen = true;
      px = x;
    }
    ctx.stroke();
  }
  // The reference label goes on top of the series, at the old end of the window
  // (the newest values stay clear), with a surface halo so a line cannot hide it.
  if (refY != null && o.refLabel) {
    ctx.save();
    ctx.textAlign = "left";
    ctx.textBaseline = "bottom";
    ctx.lineJoin = "round";
    ctx.lineWidth = 4;
    ctx.strokeStyle = C.surface;
    ctx.strokeText(o.refLabel, m.l + 6, refY - 3);
    ctx.fillStyle = C.ink2;
    ctx.fillText(o.refLabel, m.l + 6, refY - 3);
    ctx.restore();
  }
  if (o.hover != null && o.hover < o.xs.length) {
    const x = Math.round(X(o.xs[o.hover])) + 0.5;
    ctx.lineWidth = 1;
    ctx.strokeStyle = C.axis;
    ctx.beginPath();
    ctx.moveTo(x, m.t);
    ctx.lineTo(x, m.t + ph);
    ctx.stroke();
    for (const s of o.series) {
      const v = s.v[o.hover];
      if (v == null || Number.isNaN(v)) continue;
      ctx.beginPath();
      ctx.arc(x, Y(v), 4, 0, 2 * Math.PI);
      ctx.fillStyle = C[s.color];
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = C.surface;
      ctx.stroke();
    }
  }
  return { m, pw, ph, X, Y, invX };
}
