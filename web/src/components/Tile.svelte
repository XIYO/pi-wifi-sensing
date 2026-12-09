<script lang="ts">
  import type { Snippet } from "svelte";

  interface Props {
    label: string;
    meta?: string;
    warning?: boolean;
    children: Snippet;
  }
  let { label, meta, warning = false, children }: Props = $props();
</script>

<article
  class={[
    "card preset-filled-surface-100-900 grid content-start gap-1 border px-4 py-3",
    warning ? "border-warning-500" : "border-surface-200-800",
  ]}
>
  <h2 class="text-sm opacity-70">{label}</h2>
  <div class="flex items-center gap-2.5 text-3xl font-semibold tabular-nums">{@render children()}</div>
  {#if meta}<p class="text-sm opacity-70">{meta}</p>{/if}
</article>
