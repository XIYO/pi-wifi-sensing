<script lang="ts">
  import { onMount } from "svelte";
  import { lutOffset } from "../lib/colors";
  import { MARGIN, hline, prep } from "../lib/draw";
  import { fitTicks } from "../lib/ticks";
  import { fmtSc, minus } from "../lib/format";
  import { palette } from "../lib/palette.svelte";
  import { tooltip } from "../lib/tooltip.svelte";
  import type { WaterfallBuffer } from "../lib/waterfall";

  interface Props {
    buf: WaterfallBuffer;
    tick: number;
    /** dB at the ends of the diverging scale */
    range: number;
    label: string;
    class?: string;
  }
  let { buf, tick, range, label, class: cls = "h-72" }: Props = $props();

  type Cell = { col: number; row: number };
  let canvas: HTMLCanvasElement;
  let hover = $state<Cell | null>(null);
  let size = $state(0);
  let raf = 0;
  // offscreen image, one pixel per subcarrier and frame
  const off = document.createElement("canvas");
  let octx: CanvasRenderingContext2D | null = null;
  let img: ImageData | null = null;
  let painted = { gen: -1, seq: 0, version: -1 };
  let geom: { pw: number; ph: number; t: number } | null = null;

  function paintRow(y: number) {
    const d = img!.data;
    const vals = buf.row(y);
    const lut = palette.lut;
    for (let c = 0; c < buf.cols; c++) {
      const v = vals[c];
      const o = c * 4;
      if (Number.isNaN(v)) {
        d[o + 3] = 0;
        continue;
      }
      const i = lutOffset(v, range);
      d[o] = lut[i];
      d[o + 1] = lut[i + 1];
      d[o + 2] = lut[i + 2];
      d[o + 3] = 255;
    }
    octx!.putImageData(img!, 0, y);
  }

  function sync() {
    const full = painted.gen !== buf.gen || painted.version !== palette.version || !octx;
    if (full) {
      off.width = buf.cols;
      off.height = buf.rows;
      octx = off.getContext("2d")!;
      img = octx.createImageData(buf.cols, 1);
      for (let y = 0; y < buf.count; y++) paintRow(y);
    } else {
      const k = buf.seq - painted.seq;
      if (k >= buf.rows) {
        octx!.clearRect(0, 0, buf.cols, buf.rows);
        for (let y = 0; y < buf.count; y++) paintRow(y);
      } else if (k > 0) {
        octx!.drawImage(off, 0, 0, buf.cols, buf.rows - k, 0, k, buf.cols, buf.rows - k);
        for (let y = 0; y < k; y++) paintRow(y);
      }
    }
    painted = { gen: buf.gen, seq: buf.seq, version: palette.version };
  }

  function draw() {
    raf = 0;
    sync();
    const C = palette.colors;
    const { ctx, w, h } = prep(canvas, palette.font);
    const m = { ...MARGIN, t: 6 };
    const pw = Math.max(10, w - m.l - m.r);
    const ph = Math.max(10, h - m.t - m.b);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(off, 0, 0, buf.cols, buf.rows, m.l, m.t, pw, ph);
    const X = (s: number) => m.l + ((s - buf.lo + 0.5) / buf.cols) * pw;
    ctx.lineWidth = 1;
    hline(ctx, m.l, m.l + pw, Math.round(m.t + ph) + 0.5, C.axis);
    ctx.fillStyle = C.ink2;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    if (buf.sc.length) {
      for (const t of fitTicks(buf.lo, buf.lo + buf.cols - 1, pw)) ctx.fillText(fmtSc(t), X(t), m.t + ph + 6);
    }
    ctx.textAlign = "right";
    ctx.fillText("지금", m.l - 8, m.t);
    if (buf.count > 1) {
      ctx.textBaseline = "bottom";
      const yb = m.t + (ph * buf.count) / buf.rows;
      ctx.fillText(`${minus((-buf.span()).toFixed(1))}초`, m.l - 8, Math.min(m.t + ph, yb));
    }
    if (hover) {
      const cw = pw / buf.cols;
      const rh = ph / buf.rows;
      ctx.strokeStyle = C.ink;
      ctx.strokeRect(m.l + hover.col * cw - 0.5, m.t + hover.row * rh - 0.5, Math.max(2, cw) + 1, Math.max(2, rh) + 1);
    }
    geom = { pw, ph, t: m.t };
  }

  $effect(() => {
    void [tick, palette.version, hover, size];
    if (!raf) raf = requestAnimationFrame(draw);
  });

  onMount(() => {
    const ro = new ResizeObserver(() => size++);
    ro.observe(canvas);
    return () => {
      ro.disconnect();
      cancelAnimationFrame(raf);
    };
  });

  function showCell(cell: Cell | null, x: number, y: number) {
    const v = cell && buf.value(cell.col, cell.row);
    if (!cell || !v) {
      hover = null;
      tooltip.hide();
      return;
    }
    hover = cell;
    const age = buf.ts[buf.ring(0)] - v.t;
    tooltip.show(
      {
        title: `서브캐리어 ${fmtSc(v.sc)}, ${age.toFixed(1)}초 전`,
        rows: [{ value: `${v.v >= 0 ? "+" : "\u2212"}${Math.abs(v.v).toFixed(1)} dB`, name: "10초 평균과의 차이" }],
      },
      x,
      y,
    );
  }

  function hit(px: number, py: number): Cell | null {
    if (!geom) return null;
    const col = Math.floor(((px - MARGIN.l) / geom.pw) * buf.cols);
    const row = Math.floor(((py - geom.t) / geom.ph) * buf.rows);
    if (col < 0 || col >= buf.cols || row < 0 || row >= buf.rows) return null;
    return { col, row };
  }

  function onpointermove(e: PointerEvent) {
    const r = canvas.getBoundingClientRect();
    showCell(hit(e.clientX - r.left, e.clientY - r.top), e.clientX, e.clientY);
  }

  function leave() {
    hover = null;
    tooltip.hide();
  }

  function onkeydown(e: KeyboardEvent) {
    if (!geom || !buf.count) return;
    const h = hover ?? { col: Math.floor(buf.cols / 2), row: 0 };
    const n = { ...h };
    if (e.key === "ArrowLeft") n.col = Math.max(0, h.col - 1);
    else if (e.key === "ArrowRight") n.col = Math.min(buf.cols - 1, h.col + 1);
    else if (e.key === "ArrowUp") n.row = Math.max(0, h.row - 1);
    else if (e.key === "ArrowDown") n.row = Math.min(buf.count - 1, h.row + 1);
    else if (e.key === "Escape") return leave();
    else return;
    e.preventDefault();
    const r = canvas.getBoundingClientRect();
    showCell(
      n,
      r.left + MARGIN.l + ((n.col + 0.5) * geom.pw) / buf.cols,
      r.top + geom.t + ((n.row + 0.5) * geom.ph) / buf.rows,
    );
  }
</script>

<div class={["relative", cls]}>
  <!-- A focusable picture of the data: arrow keys move a tooltip over the values. -->
  <!-- svelte-ignore a11y_no_interactive_element_to_noninteractive_role -->
  <canvas
    bind:this={canvas}
    class="focus-visible:outline-primary-500 block size-full rounded-sm focus-visible:outline-2 focus-visible:outline-offset-2"
    tabindex="0"
    role="img"
    aria-label={label}
    {onpointermove}
    onpointerleave={leave}
    onblur={leave}
    {onkeydown}
  ></canvas>
</div>
