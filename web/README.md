# 대시보드 (web)

`csi_motion.py`의 데이터를 보여 주는 화면이다. Svelte 5, [Vite+](https://viteplus.dev)
(Vite, Vitest, Oxlint, Oxfmt), [Skeleton](https://www.skeleton.dev)과 Tailwind CSS 4로
만들었다. 빌드 결과(`../out/web`)는 정적 파일이고, `csi_motion.py`가 서빙한다.

## 개발

```bash
vp install
../csi_motion/synth_pcap.py /tmp/demo.pcap --seconds 900   # Pi가 없으면 합성 데이터
../csi_motion/csi_motion.py --pcap /tmp/demo.pcap &          # 데이터 서버, 포트 8550
vp dev                                                       # /events, /api를 8550으로 프록시
```

Pi의 실제 데이터를 보려면 SSH 터널로 Pi의 8550 포트를 로컬 8550에 연결한 뒤
`vp dev`를 실행한다. 다른 주소는 `CSI_BACKEND=http://host:port vp dev`로 지정한다.

| 명령           | 하는 일                                            |
| -------------- | -------------------------------------------------- |
| `vp dev`       | 개발 서버                                          |
| `vp build`     | `../out/web`에 빌드 (`../run.sh build web`과 같다) |
| `vp test`      | Vitest 단위 테스트 (`src/**/*.test.ts`)            |
| `vp check`     | 포맷, 린트, 타입 검사                              |
| `vp run check` | `vp check`와 `svelte-check`                        |

## 구조

- `src/lib/live.svelte.ts`: `/events` 스트림 상태 (meta, stats, frame)
- `src/lib/draw.ts`, `src/components/LineChart.svelte`, `Heatmap.svelte`: 캔버스 차트.
  초당 20프레임을 그리므로 DOM 대신 캔버스를 쓰고, 값은 표로 보기에 텍스트로도 둔다.
- `src/lib/colors.ts`, `palette.svelte.ts`: 차트 색. `app.css`의 `--chart-*` 변수에서
  읽으므로 라이트/다크 설정을 따른다.

서버의 Content-Security-Policy는 스크립트와 스타일시트를 같은 서버에서만 받는다.
템플릿에 정적인 `style="..."` 대신 클래스나 `style:` 지시어를 쓴다.
