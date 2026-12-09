<script lang="ts">
  import { live } from "../lib/live.svelte";
  import ChartCard from "./ChartCard.svelte";

  const host = $derived(live.host);
</script>

<ChartCard
  title="Wi-Fi 국가 설정"
  sub="CSI를 받는 동안 wlan0은 공유기에 연결되어 있지 않다. 그래서 공유기가 알려 주는 국가 대신 Pi에 설정한 국가의 규정을 따른다."
>
  {#if host}
    <p class="text-sm">
      지금 이 Pi의 Wi-Fi 국가: <strong class="font-mono">{host.country ?? "알 수 없음"}</strong>
    </p>
  {/if}
  <p class="text-sm">
    실제 위치와 다르면 펌웨어가 일부 채널을 오류 없이 막아서 CSI가 들어오지 않는다. 예를 들어 GB에서는 149~165번 채널이 막히고
    36~48번은 된다. 국가를 실제 위치로 맞춘다. 한국은 KR이다.
  </p>
  <pre class="bg-surface-200-800 overflow-x-auto rounded p-3 text-xs"><code
      >sudo raspi-config nonint do_wifi_country KR   # 영구 설정, 부팅 옵션에 기록
sudo iw reg set KR                            # 재부팅 전까지만
iw reg get                                    # 지금 국가 확인
sudo devices/rpi4/csi.py status               # CSI를 켠 뒤 실제 채널 확인</code
    ></pre>
</ChartCard>
