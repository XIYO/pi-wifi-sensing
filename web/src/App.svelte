<script lang="ts">
  import { onMount } from "svelte";
  import { SegmentedControl } from "@skeletonlabs/skeleton-svelte";
  import HistoryView from "./components/HistoryView.svelte";
  import LiveView from "./components/LiveView.svelte";
  import Tooltip from "./components/Tooltip.svelte";
  import { live } from "./lib/live.svelte";
  import { palette } from "./lib/palette.svelte";

  const subtitle = $derived.by(() => {
    const m = live.meta;
    const s = live.stats;
    const c = live.host?.country;
    const country = c ? `Wi-Fi 국가 ${c}` : null;
    const parts = m
      ? [`${m.label}, 송신기 ${m.mac}`, `코어 ${m.core}, 스트림 ${m.ss}`, `채널 ${m.channel}`, m.chip]
      : ["CSI 프레임을 기다리는 중"];
    if (m && s) parts.push(`입력 ${s.source}`);
    if (country) parts.push(country);
    return parts.join(" \u00b7 ");
  });
  const connText = $derived({ connecting: "연결 중", live: "수신 중", down: "다시 연결하는 중" }[live.conn]);

  type View = "live" | "history";
  let view = $state<View>(location.hash === "#history" ? "history" : "live");

  function setView(v: string | null) {
    view = v === "history" ? "history" : "live";
    history.replaceState(null, "", view === "history" ? "#history" : location.pathname + location.search);
  }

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
    <div class="flex flex-wrap items-center gap-4">
      <SegmentedControl value={view} onValueChange={(d) => setView(d.value)}>
        <SegmentedControl.Label class="sr-only">화면</SegmentedControl.Label>
        <SegmentedControl.Control>
          <SegmentedControl.Indicator />
          <SegmentedControl.Item value="live">
            <SegmentedControl.ItemText>실시간</SegmentedControl.ItemText>
            <SegmentedControl.ItemHiddenInput />
          </SegmentedControl.Item>
          <SegmentedControl.Item value="history">
            <SegmentedControl.ItemText>기록</SegmentedControl.ItemText>
            <SegmentedControl.ItemHiddenInput />
          </SegmentedControl.Item>
        </SegmentedControl.Control>
      </SegmentedControl>
      <p class="flex items-center gap-2 text-sm whitespace-nowrap opacity-80" role="status">
        <span class={["size-2 rounded-full", live.conn === "live" ? "bg-success-500" : "bg-surface-400-600"]} aria-hidden="true"></span>
        {connText}
      </p>
    </div>
  </header>
  {#if view === "live"}
    <LiveView />
  {:else}
    <HistoryView />
  {/if}
</main>

<Tooltip />
