<script lang="ts">
  import { cssVar } from "../lib/colors";
  import type { ChartSpec } from "../lib/draw";
  import { fmtNum, fmtSc, fmtTime, minus } from "../lib/format";
  import { live, MOTION_SPAN } from "../lib/live.svelte";
  import { motionSeries, type MotionSeries } from "../lib/motion";
  import { fitTicks, niceTicks } from "../lib/ticks";
  import type { TipContent } from "../lib/types";
  import ChartCard from "./ChartCard.svelte";
  import CountryCard from "./CountryCard.svelte";
  import Heatmap from "./Heatmap.svelte";
  import LegendKey from "./LegendKey.svelte";
  import LineChart from "./LineChart.svelte";
  import TableWrap from "./TableWrap.svelte";
  import Tile from "./Tile.svelte";

  const WF_RANGE = 3;
  const S1 = cssVar("s1");
  const S2 = cssVar("s2");
  const PI = Math.PI;
  const PHASE_LABELS = new Map([
    [-PI, "\u2212\u03c0"],
    [-PI / 2, "\u2212\u03c0/2"],
    [0, "0"],
    [PI / 2, "\u03c0/2"],
    [PI, "\u03c0"],
  ]);

  const stats = $derived(live.stats);
  const meta = $derived(live.meta);
  const status = $derived(!stats || stats.calibrating ? "calibrating" : stats.motion ? "motion" : "still");
  let motionOpen = $state(false);
  let scOpen = $state(false);

  // ---- motion score
  let motion: MotionSeries = motionSeries([]);
  function motionSpec(): ChartSpec {
    motion = motionSeries(live.motion);
    const thr = live.meta?.threshold ?? 2;
    let maxR = thr * 2;
    for (const v of motion.v) if (v != null && v > maxR) maxR = v;
    const y1 = Math.max(niceTicks(0, maxR, 4).at(-1) ?? maxR, maxR);
    return {
      x0: -MOTION_SPAN,
      x1: 0,
      y0: 0,
      y1,
      xs: motion.xs,
      series: [{ v: motion.v, color: "s1" }],
      xTicks: (pw) => (pw < 380 ? [-60, -40, -20, 0] : [-60, -50, -40, -30, -20, -10, 0]),
      xFmt: (t) => (t === 0 ? "지금" : `${minus(t)}초`),
      yTicks: niceTicks(0, y1, 4),
      yFmt: (t) => `${t}\u00d7`,
      gap: 2.5,
      ref: thr,
      refLabel: `임계값 ${thr}\u00d7`,
      bands: motion.bands,
    };
  }
  function motionTip(i: number): TipContent {
    const p = motion.pts[i];
    return {
      title: fmtTime(p.t),
      rows: [
        { color: S1, value: p.r == null ? "\u2013" : `${p.r.toFixed(2)}\u00d7`, name: "점수 비율" },
        { value: p.r == null ? "보정 중" : p.m ? "움직임" : "움직임 없음", name: "상태" },
      ],
    };
  }

  // ---- subcarrier amplitude and phase
  let yAmp: [number, number] | null = null;
  let shrink = 0;
  function ampSpec(): ChartSpec {
    const f = live.frame;
    const sc = live.meta?.sc ?? [];
    const amp = f?.amp ?? [];
    const mean = f?.mean ?? [];
    let lo = Infinity;
    let hi = -Infinity;
    for (const v of amp.concat(mean)) {
      if (v > -60) {
        lo = Math.min(lo, v);
        hi = Math.max(hi, v);
      }
    }
    if (!Number.isFinite(lo)) [lo, hi] = [-10, 5];
    const tl = Math.floor((lo - 1) / 5) * 5;
    const th = Math.ceil((hi + 1) / 5) * 5;
    // grow at once, shrink only after 60 redraws (about 3 s) of a smaller range
    if (!yAmp || tl < yAmp[0] || th > yAmp[1]) {
      yAmp = yAmp ? [Math.min(tl, yAmp[0]), Math.max(th, yAmp[1])] : [tl, th];
      shrink = 0;
    } else if ((tl > yAmp[0] || th < yAmp[1]) && ++shrink > 60) {
      yAmp = [tl, th];
      shrink = 0;
    }
    const [y0, y1] = yAmp;
    return {
      x0: sc[0] ?? -1,
      x1: sc.at(-1) ?? 1,
      y0,
      y1,
      xs: sc,
      series: [
        { v: mean, color: "s2" },
        { v: amp, color: "s1" },
      ],
      xTicks: (pw) => (sc.length ? fitTicks(sc[0], sc[sc.length - 1], pw) : []),
      xFmt: fmtSc,
      yTicks: niceTicks(y0, y1, 4),
      yFmt: (t) => minus(t),
      gap: 1.5,
    };
  }
  function ampTip(i: number): TipContent {
    const f = live.frame!;
    return {
      title: `서브캐리어 ${fmtSc(live.meta!.sc[i])}`,
      rows: [
        { color: S1, value: fmtNum(f.amp[i], 1, " dB"), name: "최신 프레임" },
        { color: S2, value: fmtNum(f.mean[i], 1, " dB"), name: "10초 평균" },
      ],
    };
  }
  function phaseSpec(): ChartSpec {
    const sc = live.meta?.sc ?? [];
    return {
      x0: sc[0] ?? -1,
      x1: sc.at(-1) ?? 1,
      y0: -PI,
      y1: PI,
      xs: sc,
      series: [{ v: live.frame?.phase ?? [], color: "s1" }],
      xTicks: (pw) => (sc.length ? fitTicks(sc[0], sc[sc.length - 1], pw) : []),
      xFmt: fmtSc,
      yTicks: [...PHASE_LABELS.keys()],
      yFmt: (t) => PHASE_LABELS.get(t) ?? "",
      gap: 1.5,
    };
  }
  function phaseTip(i: number): TipContent {
    return {
      title: `서브캐리어 ${fmtSc(live.meta!.sc[i])}`,
      rows: [{ color: S1, value: fmtNum(live.frame!.phase[i], 2, " rad"), name: "위상 잔차" }],
    };
  }
  const middle = (n: number) => Math.floor(n / 2);

  // ---- tables (refreshed with stats, once per second)
  const events = $derived(stats ? stats.events.slice().reverse() : []);
  const historyRows = $derived(motionOpen && stats ? stats.history.slice().reverse() : []);
  const scRows = $derived.by(() => {
    void stats;
    const f = live.frame;
    const sc = meta?.sc ?? [];
    if (!scOpen || !f || f.amp.length !== sc.length) return [];
    return sc.map((s, k) => ({ s, amp: f.amp[k], mean: f.mean[k], phase: f.phase[k] }));
  });
  const ppsMeta = $derived.by(() => {
    if (!stats) return "\u2013";
    const o = stats.outliers ? `, 단발성 프레임 ${stats.outliers}개 제외` : "";
    return `분석 중인 스트림에서 ${stats.pps_sel}개${o}`;
  });
</script>

<section class="grid grid-cols-[repeat(auto-fit,minmax(200px,1fr))] gap-4" aria-label="현재 상태">
  <Tile
    label="움직임"
    warning={status === "motion"}
    meta={status === "calibrating"
      ? "기준선을 재는 동안 움직이지 않는다"
      : `기준선 점수 ${fmtNum(stats?.base, 4)}`}
  >
    {#if status === "motion"}
      <span class="badge-icon bg-warning-500 text-warning-contrast-500 size-6 text-sm font-bold" aria-hidden="true">!</span>
    {:else}
      <span
        class={["inline-block size-6 rounded-full border-2 border-current opacity-60", status === "calibrating" && "border-dotted"]}
        aria-hidden="true"
      ></span>
    {/if}
    <span>{status === "calibrating" ? "보정 중" : status === "motion" ? "감지됨" : "없음"}</span>
  </Tile>
  <Tile label="점수 비율" meta={`임계값 ${stats?.threshold ?? "\u2013"}\u00d7`}>
    {fmtNum(stats?.ratio, 2, "\u00d7")}
  </Tile>
  <Tile label="초당 CSI 프레임" meta={ppsMeta}>{stats?.pps ?? "\u2013"}</Tile>
  <Tile label="RSSI" meta="dBm, 분석 중인 스트림">{fmtNum(stats?.rssi, 0)}</Tile>
</section>

<ChartCard title="움직임 점수, 최근 60초" sub="정규화한 진폭의 이동 분산을 정지 기준선의 배수로 나타낸다">
  {#snippet legend()}
    <LegendKey color={S1}>점수 비율</LegendKey>
    <LegendKey kind="dash">임계값</LegendKey>
    <LegendKey kind="wash">움직임 감지</LegendKey>
  {/snippet}
  <LineChart
    class="h-52"
    label="최근 60초의 움직임 점수 비율. 값은 아래 표로 보기에 있다."
    tick={live.tick}
    spec={motionSpec}
    tip={motionTip}
  />
  {#snippet table()}
    <details class="text-sm" bind:open={motionOpen}>
      <summary class="cursor-pointer opacity-70">표로 보기</summary>
      <TableWrap label="초당 움직임 점수 비율 표" class="mt-2">
          <thead class="bg-surface-100-900 sticky top-0">
            <tr><th>시각</th><th class="text-right!">비율</th><th>상태</th></tr>
          </thead>
          <tbody>
            {#each historyRows as [t, r, m] (t)}
              <tr>
                <td>{fmtTime(t)}</td>
                <td class="text-right tabular-nums">{fmtNum(r, 2, "\u00d7")}</td>
                <td>
                  {#if r == null}보정 중{:else if m}<span class="badge preset-filled-warning-500">움직임</span>{:else}움직임 없음{/if}
                </td>
              </tr>
            {:else}
              <tr><td colspan="3">데이터 없음</td></tr>
            {/each}
          </tbody>
        </TableWrap>
    </details>
  {/snippet}
</ChartCard>

<div class="grid grid-cols-[repeat(auto-fit,minmax(min(100%,460px),1fr))] gap-4">
  <ChartCard title="서브캐리어 진폭" sub="서브캐리어 번호별, 각 프레임의 평균 진폭 대비 dB" subgrid>
    {#snippet legend()}
      <LegendKey color={S1}>최신 프레임</LegendKey>
      <LegendKey color={S2}>10초 평균</LegendKey>
    {/snippet}
    <LineChart
      label="최신 프레임과 10초 평균의 서브캐리어별 진폭. 값은 서브캐리어 표로 보기에 있다."
      tick={live.tick}
      spec={ampSpec}
      tip={ampTip}
      start={middle}
    />
    {#snippet table()}
      <details class="text-sm" bind:open={scOpen}>
        <summary class="cursor-pointer opacity-70">표로 보기 (모든 서브캐리어)</summary>
        <TableWrap label="서브캐리어별 최신 프레임 표" class="mt-2">
            <thead class="bg-surface-100-900 sticky top-0">
              <tr>
                <th>서브캐리어</th>
                <th class="text-right!">최신 (dB)</th>
                <th class="text-right!">평균 (dB)</th>
                <th class="text-right!">편차 (dB)</th>
                <th class="text-right!">위상 (rad)</th>
              </tr>
            </thead>
            <tbody class="tabular-nums">
              {#each scRows as r (r.s)}
                <tr>
                  <td>{fmtSc(r.s)}</td>
                  <td class="text-right">{fmtNum(r.amp, 1)}</td>
                  <td class="text-right">{fmtNum(r.mean, 1)}</td>
                  <td class="text-right">{fmtNum(r.amp - r.mean, 1)}</td>
                  <td class="text-right">{fmtNum(r.phase, 2)}</td>
                </tr>
              {:else}
                <tr><td colspan="5">데이터 없음</td></tr>
              {/each}
            </tbody>
          </TableWrap>
      </details>
    {/snippet}
  </ChartCard>
  <ChartCard title="서브캐리어 위상" sub="서브캐리어 번호별 라디안, 선형 성분(타이밍 오프셋과 공통 위상)을 뺀 값" subgrid>
    <LineChart
      label="선형 성분을 뺀 최신 프레임의 서브캐리어별 위상. 값은 서브캐리어 표로 보기에 있다."
      tick={live.tick}
      spec={phaseSpec}
      tip={phaseTip}
      start={middle}
    />
  </ChartCard>
</div>

<ChartCard title="시간에 따른 진폭 편차" sub="가로는 서브캐리어, 세로는 프레임(맨 위가 최신): 진폭에서 10초 평균을 뺀 값">
  {#snippet legend()}
    <li class="flex items-center gap-2">
      <span>{minus(-WF_RANGE)} dB</span>
      <span class="rounded-xs inline-block h-2.5 w-40 bg-linear-to-r/oklab from-(--chart-div-neg) via-(--chart-div-mid) to-(--chart-div-pos)" aria-hidden="true"></span>
      <span>+{WF_RANGE} dB</span>
    </li>
  {/snippet}
  <Heatmap
    buf={live.wf}
    tick={live.tick}
    range={WF_RANGE}
    label="최근 프레임의 서브캐리어별 진폭 편차 히트맵. 현재 값은 서브캐리어 표로 보기에 있다."
  />
</ChartCard>

<div class="grid grid-cols-[repeat(auto-fit,minmax(min(100%,460px),1fr))] gap-4">
  <ChartCard title="움직임 이벤트">
    <TableWrap label="움직임 이벤트 표">
        <thead class="bg-surface-100-900 sticky top-0">
          <tr><th>시작</th><th class="text-right!">지속</th><th class="text-right!">최고 비율</th></tr>
        </thead>
        <tbody class="tabular-nums">
          {#each events as e (e.start)}
            <tr>
              <td>{fmtTime(e.start)}</td>
              <td class="text-right">{e.ongoing ? "진행 중, " : ""}{(e.end - e.start).toFixed(1)}초</td>
              <td class="text-right">{e.peak.toFixed(2)}×</td>
            </tr>
          {:else}
            <tr><td colspan="3">아직 없음</td></tr>
          {/each}
        </tbody>
      </TableWrap>
  </ChartCard>
  <ChartCard title="수신 스트림, 최근 10초">
    <TableWrap label="수신 스트림 표">
        <thead class="bg-surface-100-900 sticky top-0">
          <tr><th>스트림</th><th>송신기</th><th class="text-right!">프레임/초</th></tr>
        </thead>
        <tbody class="tabular-nums">
          {#each stats?.classes ?? [] as c (c.label + c.mac)}
            <tr>
              <td>{c.label}{#if c.selected}&nbsp;<span class="badge preset-tonal-primary">분석 중</span>{/if}</td>
              <td class="font-mono text-xs">{c.mac}</td>
              <td class="text-right">{c.pps.toFixed(1)}</td>
            </tr>
          {:else}
            <tr><td colspan="3">수신한 프레임 없음</td></tr>
          {/each}
        </tbody>
      </TableWrap>
  </ChartCard>
</div>

<CountryCard />
