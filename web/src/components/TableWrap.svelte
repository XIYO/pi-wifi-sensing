<script lang="ts">
  import type { Snippet } from "svelte";

  interface Props {
    /** accessible name of the scrollable region */
    label: string;
    class?: string;
    children: Snippet;
  }
  let { label, class: cls = "", children }: Props = $props();
</script>

<!-- A scrollable region must take keyboard focus so it can be scrolled. -->
<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
<div
  class={["table-wrap border-surface-200-800 rounded-base max-h-80 overflow-auto border", cls]}
  tabindex="0"
  role="region"
  aria-label={label}
>
  <table class="table">
    {@render children()}
  </table>
</div>
