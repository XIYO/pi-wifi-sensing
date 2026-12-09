<script lang="ts">
  import { untrack } from "svelte";
  import { SegmentedControl } from "@skeletonlabs/skeleton-svelte";
  import { cssVar } from "../lib/colors";
  import type { ChartSpec } from "../lib/draw";
  import { fmtDuration, fmtNum, fmtTime } from "../lib/format";
  import { live } from "../lib/live.svelte";
  import { niceTicks } from "../lib/ticks";
  import { timeAxis, type TimeAxis } from "../lib/timeaxis";
  import type { History, TipContent } from "../lib/types";
  import ChartCard from "./ChartCard.svelte";
  import LegendKey from "./LegendKey.svelte";
  import LineChart from "./LineChart.svelte";
  import TableWrap from "./TableWrap.svelte";
  import Tile from "./Tile.svelte";

  const RANGES = [
    { value: "3600", label: "1시간" },
    { value: "21600", label: "6시간" },
    { value: "86400", label: "24시간" },
    { value: "604800", label: "7일" },
  ];
  const REFRESH_MS = 30_000;
  const S1 = cssVar("s1");
  const S2 = cssVar("s2");

  let range = $state("3600");
  let data = $state.raw<History | null>(null);
  let problem = $state<"off" | "error" | null>(null);
  let loading = $state(false);
  let tick = $state(0);

  async function load(r: string) {
    const q = new URLSearchParams({ range: r, points: "600" });
    // end at the newest data, which is in the past when a capture is replayed
    const t = untrack(() => live.stats?.t);
    if (t) q.set("until", String(Math.ceil(t) + 1));
    loading = true;
    try {
      const res = await fetch(`api/history?${q}`);
      if (res.status === 404) {
        problem = "off";
        data = null;
      } else if (!res.ok) {
        problem = "error";
      } else {
        data = await res.json();
        problem = null;
        tick++;
      }
    } catch {
      problem = "error";
    } finally {
      loading = false;
    }
  }

  $effect(() => {
    const r = range;
    void load(r);
    const id = setInterval(() => load(r), REFRESH_MS);
    return () => clearInterval(id);
  });

  // ---- chart
  let xs: number[] = [];
  let axis: TimeAxis | null = null;
  function spec(): ChartSpec {
    const d = data!;
    const half = d.step / 2;
    xs = d.points.map((p) => p[0] + half);
    const avg = d.points.map((p) => p[1]);
    const max = d.points.map((p) => p[2]);
    const bands: [number, number][] = [];
    for (const p of d.points) {
      if (!p[3]) continue;
      const last = bands.at(-1);
      if (last && p[0] - last[1] < d.step * 1.5) last[1] = p[0] + d.step;
      else bands.push([p[0], p[0] + d.step]);
    }
    let top = d.threshold * 2;
    for (const v of max) if (v != null && v > top) top = v;
    const y1 = Math.max(niceTicks(0, top, 4).at(-1) ?? top, top);
    return {
      x0: d.since,
      x1: d.until,
      y0: 0,
      y1,
      xs,
      series: [
        { v: max, color: "s2" },
        { v: avg, color: "s1" },
      ],
      xTicks: (pw) => (axis = timeAxis(d.since, d.until, pw)).ticks,
      xFmt: (t) => axis?.format(t) ?? "",
      yTicks: niceTicks(0, y1, 4),
      yFmt: (t) => `${t}\u00d7`,
      gap: d.step * 1.5,
      ref: d.threshold,
      refLabel: `임계값 ${d.threshold}\u00d7`,
      bands,
    };
  }
  function tip(i: number): TipContent {
    const d = data!;
    const [b, avg, max, frac, pps] = d.points[i];
    return {
      title: d.step > 1 ? `${fmtTime(b)}부터 ${stepText(d.step)}` : fmtTime(b),
      rows: [
        { color: S1, value: fmtNum(avg, 2, "\u00d7"), name: "평균 비율" },
        { color: S2, value: fmtNum(max, 2, "\u00d7"), name: "최대 비율" },
        { value: frac == null ? "\u2013" : `${Math.round(frac * 100)}%`, name: "움직임이 있던 시간" },
        { value: fmtNum(pps, 1, "/초"), name: "CSI 프레임" },
      ],
    };
  }

  /** Bucket length: whole seconds, so "6초" rather than "6.0초". */
  const stepText = (s: number): string => (s < 60 ? `${s}초` : fmtDuration(s));

  const summary = $derived(data?.summary);
</script>

<div class="flex flex-wrap items-center justify-between gap-4">
  <SegmentedControl value={range} onValueChange={(d) => (range = d.value ?? range)}>
    <SegmentedControl.Label class="sr-only">기간</SegmentedControl.Label>
    <SegmentedControl.Control>
      <SegmentedControl.Indicator />
      {#each RANGES as r (r.value)}
        <SegmentedControl.Item value={r.value}>
          <SegmentedControl.ItemText>{r.label}</SegmentedControl.ItemText>
          <SegmentedControl.ItemHiddenInput />
        </SegmentedControl.Item>
      {/each}
    </SegmentedControl.Control>
  </SegmentedControl>
  <p class="text-sm opacity-70" role="status">
    {#if loading}불러오는 중{:else if data}30초마다 새로 고침{/if}
  </p>
</div>

{#if problem === "off"}
  <section class="card preset-filled-surface-100-900 border-surface-200-800 grid gap-2 border p-4">
    <h2 class="font-semibold">기록 저장이 꺼져 있다</h2>
    <p class="text-sm opacity-80">
      <code class="code">--iface</code>로 실행하면 저장소의 <code class="code">data/csi.db</code>에 기본으로 저장한다.
      <code class="code">--pcap</code>으로 재생할 때는 <code class="code">--db 파일</code>로 켠다.
    </p>
  </section>
{:else if problem === "error" && !data}
  <section class="card preset-filled-surface-100-900 border-surface-200-800 border p-4">
    <p>기록을 불러오지 못했다. 서버가 실행 중인지 확인한다.</p>
  </section>
{:else if data}
  <section class="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-4" aria-label="기간 요약">
    <Tile label="움직임 이벤트" meta="기간 안에 시작했거나 이어진 것">{summary?.events ?? 0}회</Tile>
    <Tile label="움직인 시간" meta="이벤트 지속 시간의 합">{fmtDuration(summary?.motion_seconds ?? 0)}</Tile>
    <Tile label="기록률" meta="기간 중 데이터가 있는 초의 비율">{Math.round((summary?.coverage ?? 0) * 100)}%</Tile>
    <Tile label="저장 시작" meta={data.last ? `마지막 ${fmtTime(data.last)}` : "저장된 데이터 없음"}>
      <span class="text-xl">{data.first ? fmtTime(data.first) : "\u2013"}</span>
    </Tile>
  </section>

  <ChartCard
    title="움직임 점수 추이"
    sub={data.step > 1
      ? `${stepText(data.step)} 단위로 묶은 점수 비율. 음영은 움직임이 있던 구간이다`
      : "초당 점수 비율. 음영은 움직임이 있던 구간이다"}
  >
    {#snippet legend()}
      <LegendKey color={S1}>평균 비율</LegendKey>
      <LegendKey color={S2}>최대 비율</LegendKey>
      <LegendKey kind="dash">임계값</LegendKey>
      <LegendKey kind="wash">움직임</LegendKey>
    {/snippet}
    {#if data.points.length}
      <LineChart class="h-64" label="기간 동안의 움직임 점수 비율. 이벤트는 아래 표에 있다." {tick} {spec} {tip} />
    {:else}
      <p class="py-10 text-center text-sm opacity-70">이 기간에 저장된 데이터가 없다.</p>
    {/if}
  </ChartCard>

  <ChartCard title="움직임 이벤트" sub="최근 것부터, 최대 500개">
    <TableWrap label="기간 안의 움직임 이벤트 표" class="max-h-[28rem]">
      <thead class="bg-surface-100-900 sticky top-0">
        <tr><th>시작</th><th class="text-right!">지속</th><th class="text-right!">최고 비율</th><th>스트림</th></tr>
      </thead>
      <tbody class="tabular-nums">
        {#each data.events as e (e.start)}
          <tr>
            <td>{fmtTime(e.start)}</td>
            <td class="text-right">
              {#if e.ongoing}<span class="badge preset-filled-warning-500">진행 중</span>{/if}
              {fmtDuration(e.end - e.start)}
            </td>
            <td class="text-right">{e.peak.toFixed(2)}×</td>
            <td class="text-xs">{e.stream ?? "\u2013"}</td>
          </tr>
        {:else}
          <tr><td colspan="4">이 기간에는 없다</td></tr>
        {/each}
      </tbody>
    </TableWrap>
  </ChartCard>
{/if}
