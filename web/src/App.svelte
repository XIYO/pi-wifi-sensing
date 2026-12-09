<script lang="ts">
  import { onMount } from "svelte";
  import LiveView from "./components/LiveView.svelte";
  import Tooltip from "./components/Tooltip.svelte";
  import { live } from "./lib/live.svelte";
  import { palette } from "./lib/palette.svelte";

  const subtitle = $derived.by(() => {
    const m = live.meta;
    const s = live.stats;
    if (!m) return "CSI 프레임을 기다리는 중";
    const parts = [`${m.label}, 송신기 ${m.mac}`, `코어 ${m.core}, 스트림 ${m.ss}`, `채널 ${m.channel}`, m.chip];
    if (s) parts.push(`입력 ${s.source}`);
    return parts.join(" \u00b7 ");
  });
  const connText = $derived({ connecting: "연결 중", live: "수신 중", down: "다시 연결하는 중" }[live.conn]);

  onMount(() => {
    palette.start();
    return live.connect();
  });
</script>

<main class="mx-auto grid max-w-7xl gap-4 p-5">
  <header class="flex flex-wrap items-start justify-between gap-4">
    <div class="grid gap-1">
      <h1 class="h4">Wi-Fi 움직임 감지</h1>
      <p class="text-sm opacity-70">{subtitle}</p>
    </div>
    <p class="flex items-center gap-2 text-sm whitespace-nowrap opacity-80" role="status">
      <span class={["size-2 rounded-full", live.conn === "live" ? "bg-success-500" : "bg-surface-400-600"]} aria-hidden="true"></span>
      {connText}
    </p>
  </header>
  <LiveView />
</main>

<Tooltip />
