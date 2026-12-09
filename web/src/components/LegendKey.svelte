<script lang="ts">
  import type { Snippet } from "svelte";

  interface Props {
    kind?: "line" | "dash" | "wash";
    /** CSS color of a line key */
    color?: string;
    children: Snippet;
  }
  let { kind = "line", color = "var(--chart-series-1)", children }: Props = $props();
</script>

<li class="inline-flex items-center gap-1.5">
  {#if kind === "line"}
    <span class="inline-block h-0.5 w-4 rounded-xs" style:background={color}></span>
  {:else if kind === "dash"}
    <span class="inline-block w-4 border-t-2 border-dashed border-current opacity-70"></span>
  {:else}
    <span class="inline-block h-3 w-4 rounded-xs bg-(--chart-warning-wash)"></span>
  {/if}
  {@render children()}
</li>
