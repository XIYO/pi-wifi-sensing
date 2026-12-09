<script lang="ts">
  import type { Snippet } from "svelte";

  interface Props {
    title: string;
    sub?: string;
    /** share the head / plot / table rows with the neighbouring card */
    subgrid?: boolean;
    legend?: Snippet;
    table?: Snippet;
    children: Snippet;
  }
  let { title, sub, subgrid = false, legend, table, children }: Props = $props();
  const id = $props.id();
</script>

<section
  class={[
    "card preset-filled-surface-100-900 border-surface-200-800 grid min-w-0 content-start gap-3 border p-4",
    subgrid && "row-span-3 grid-rows-subgrid",
  ]}
  aria-labelledby={id}
>
  <header class="grid content-start gap-1">
    <h2 id={id} class="font-semibold">{title}</h2>
    {#if sub}<p class="text-sm opacity-70">{sub}</p>{/if}
    {#if legend}
      <ul class="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-xs opacity-80">{@render legend()}</ul>
    {/if}
  </header>
  {@render children()}
  {#if table}{@render table()}{:else if subgrid}<div></div>{/if}
</section>
