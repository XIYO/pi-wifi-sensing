<script lang="ts">
  import { tooltip } from "../lib/tooltip.svelte";

  let w = $state(0);
  let h = $state(0);
  let vw = $state(1024);
  let vh = $state(768);
  const left = $derived.by(() => {
    let l = tooltip.x + 14;
    if (l + w > vw - 8) l = tooltip.x - w - 14;
    return Math.max(8, l);
  });
  const top = $derived.by(() => {
    let t = tooltip.y + 14;
    if (t + h > vh - 8) t = tooltip.y - h - 14;
    return Math.max(8, t);
  });
</script>

<svelte:window bind:innerWidth={vw} bind:innerHeight={vh} />

{#if tooltip.content}
  <div
    class="card preset-filled-surface-50-950 border-surface-200-800 pointer-events-none fixed z-10 grid min-w-36 gap-1 border px-2.5 py-2 text-xs shadow-xl"
    style:left="{left}px"
    style:top="{top}px"
    bind:clientWidth={w}
    bind:clientHeight={h}
  >
    <div class="opacity-70">{tooltip.content.title}</div>
    {#each tooltip.content.rows as r (r.name)}
      <div class="grid grid-cols-[14px_auto_1fr] items-center gap-2">
        <span class="h-0.5 w-3.5 rounded-xs" style:background={r.color ?? "transparent"}></span>
        <span class="font-semibold tabular-nums">{r.value}</span>
        <span class="opacity-70">{r.name}</span>
      </div>
    {/each}
  </div>
{/if}
