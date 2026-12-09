<script lang="ts">
  import { onMount } from "svelte";
  import { drawLines, type ChartSpec, type Geom } from "../lib/draw";
  import { palette } from "../lib/palette.svelte";
  import { nearest } from "../lib/ticks";
  import { tooltip } from "../lib/tooltip.svelte";
  import type { TipContent } from "../lib/types";

  interface Props {
    /** accessible name; say where the values are as text */
    label: string;
    /** changes whenever the data behind spec changes */
    tick: number;
    spec: () => ChartSpec;
    tip: (i: number) => TipContent;
    /** point the keyboard starts at, for n points */
    start?: (n: number) => number;
    class?: string;
  }
  let { label, tick, spec, tip, start = (n) => n - 1, class: cls = "h-56" }: Props = $props();

  let canvas: HTMLCanvasElement;
  let hover = $state<number | null>(null);
  let size = $state(0);
  let geom: Geom | null = null;
  let xs: ArrayLike<number> = [];
  let raf = 0;

  function draw() {
    raf = 0;
    const s = spec();
    xs = s.xs;
    if (hover != null && hover >= xs.length) hover = null;
    geom = drawLines(canvas, { ...s, hover }, palette.colors, palette.font);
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

  function show(i: number, x: number, y: number) {
    hover = i;
    tooltip.show(tip(i), x, y);
  }

  function hide() {
    hover = null;
    tooltip.hide();
  }

  function onpointermove(e: PointerEvent) {
    if (!geom || !xs.length) return;
    const px = e.clientX - canvas.getBoundingClientRect().left;
    if (px < geom.m.l - 12 || px > geom.m.l + geom.pw + 12) return hide();
    const i = nearest(xs, geom.invX(px));
    if (i != null) show(i, e.clientX, e.clientY);
  }

  function showAt(i: number) {
    if (!geom) return;
    const r = canvas.getBoundingClientRect();
    show(i, r.left + geom.X(xs[i]), r.top + geom.m.t + 8);
  }

  function onfocus() {
    if (xs.length) showAt(Math.max(0, Math.min(xs.length - 1, start(xs.length))));
  }

  function onkeydown(e: KeyboardEvent) {
    const n = xs.length;
    if (!n) return;
    const cur = hover ?? start(n);
    let i: number;
    if (e.key === "ArrowLeft") i = Math.max(0, cur - 1);
    else if (e.key === "ArrowRight") i = Math.min(n - 1, cur + 1);
    else if (e.key === "Home") i = 0;
    else if (e.key === "End") i = n - 1;
    else if (e.key === "Escape") return hide();
    else return;
    e.preventDefault();
    showAt(i);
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
    onpointerleave={hide}
    onblur={hide}
    {onfocus}
    {onkeydown}
  ></canvas>
</div>
