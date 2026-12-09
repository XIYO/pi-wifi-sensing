# pi-wifi-sensing

라즈베리파이 4의 내장 Wi-Fi로 사람의 움직임을 감지하는 실험이다. 카메라나 별도
센서 없이, 공유기가 보내는 Wi-Fi 신호의 채널 상태 정보(CSI, Channel State
Information)가 사람의 움직임에 따라 흔들리는 정도를 보고 움직임을 판단한다.
결과는 브라우저 대시보드로 실시간으로 볼 수 있다.

![csi_motion 대시보드](docs/dashboard.png)

## 구성

이 실험에서 직접 작성한 코드는 이 저장소에 있다. 펌웨어 패치와 드라이버는
nexmon 프로젝트를 submodule로 특정 커밋에 고정해 쓴다.

| 경로 | 내용 |
|---|---|
| `csi_motion/` | CSI 수집, 움직임 감지, 대시보드 서버 (Python 표준 라이브러리만 사용) |
| `web/` | 대시보드 화면 (Svelte 5, Vite+, Skeleton, Tailwind). 빌드 결과는 `out/web` |
| `scripts/` | Pi에서 드라이버와 펌웨어를 올리고 내리는 스크립트, CSI 수집 시작 |
| `firmware/` | 펌웨어 빌드용 i386 Docker 환경 |
| `setup.sh` | 펌웨어와 대시보드 빌드, Pi에서 드라이버와 도구 빌드 및 배치 |
| `nexmon/` | submodule, [XIYO/nexmon](https://github.com/XIYO/nexmon): 펌웨어 패치 프레임워크, `nexutil`, 커널 6.18용 brcmfmac nexmon 드라이버 (`patches/driver/brcmfmac_6.18.y-nexmon`) |
| `nexmon_csi/` | submodule, [seemoo-lab/nexmon_csi](https://github.com/seemoo-lab/nexmon_csi) 원본: CSI 추출 펌웨어 패치, `makecsiparams` |

nexmon과 nexmon_csi는 TU Darmstadt SEEMOO Lab의 프로젝트다. `nexmon/`은 커널
6.18 드라이버를 추가한 fork이고, 원본은
[seemoo-lab/nexmon](https://github.com/seemoo-lab/nexmon)이다.

## 준비물

- Raspberry Pi 4 Model B, Raspberry Pi OS(Debian 13), 커널 `6.18.x`
- Pi의 유선 연결 (CSI 수집 중에는 Wi-Fi 연결이 끊긴다)
- 펌웨어를 빌드할 Docker 호스트 (Mac, x86 Linux 등)
- 대시보드를 빌드할 [Vite+](https://viteplus.dev) (`vp`) 또는 Node.js와 pnpm. Pi에는 빌드 결과만 있으면 된다
- 감지에 쓸 Wi-Fi 공유기 (Pi와 같은 공간)
- 실제 위치로 맞춘 Pi의 Wi-Fi 국가 (`sudo raspi-config nonint do_wifi_country KR`).
  다르면 일부 채널에서 CSI가 들어오지 않는다 ([이유](csi_motion/README.md#wi-fi-국가))

## 설치

### 1. 받기

```bash
git clone --recursive https://github.com/XIYO/pi-wifi-sensing.git
cd pi-wifi-sensing
```

이미 받았다면 `git submodule update --init`으로 submodule을 받는다.

### 2. 펌웨어 빌드 (Docker 호스트)

```bash
./setup.sh firmware
```

i386 Debian 컨테이너에서 nexmon_csi 펌웨어(bcm43455c0, 7.45.189)를 빌드하고
`out/brcmfmac43455-sdio.bin`에 둔다. nexmon의 ARM 툴체인이 x86 바이너리라서
i386 컨테이너를 쓴다. Apple silicon에서는 에뮬레이션으로 돌아가서 몇 분 걸린다.
빌드는 임시 디렉터리의 사본에서 하고, nexmon의 `statistics.mk`가 빌드 정보를
nexmon.org로 보내지 않도록 `DISABLE_STATISTICS`를 만든다.
Pi에서 직접 빌드하려면 i386 에뮬레이션(qemu binfmt)이 필요하므로 다른 호스트에서
빌드해 옮기는 편이 낫다.

### 3. 대시보드 빌드

```bash
./setup.sh web
```

`web/`의 Svelte 앱을 Vite+로 빌드해 `out/web`에 둔다. 결과는 정적 파일이라
`csi_motion.py`가 그대로 서빙하고, Pi에 Node.js가 없어도 된다.

빌드한 펌웨어와 대시보드를 Pi의 같은 저장소로 옮긴다.

```bash
rsync -a out/ pi:pi-wifi-sensing/out/
```

### 4. 드라이버와 도구 (Pi)

```bash
sudo apt install linux-headers-$(uname -r) build-essential
./setup.sh pi
```

6.18용 nexmon brcmfmac 드라이버, `nexutil`, `makecsiparams`를 빌드하고 스크립트,
펌웨어와 함께 `~/nexmon-test`에 모은다. 다른 위치를 쓰려면 `NEXMON_TEST`를
지정한다. 시스템 파일(`/lib/modules`, `/lib/firmware`)은 건드리지 않는다.

## 사용

### CSI 수집 켜기

`wlan0`이 공유기에 연결되어 있을 때 공유기의 BSSID와 채널을 확인한다.

```bash
iw dev wlan0 link    # Connected to <BSSID>
iw dev wlan0 info    # channel 36 (5180 MHz), width: 80 MHz  →  -c 36/80
```

그 값으로 CSI 수집을 켠다.

```bash
~/nexmon-test/csi-start.sh -c 36/80 -C 1 -N 1 -m <BSSID>
```

순정 드라이버를 내리고 nexmon 드라이버와 CSI 펌웨어를 올린 뒤, 해당 공유기에서
오는 프레임의 CSI를 `wlan0`으로 UDP 5500 패킷으로 보내게 한다.

### 대시보드 보기

다른 컴퓨터에서 SSH 터널과 함께 실행한다. Ctrl-C로 둘 다 끝난다.

```bash
ssh -t -L 8550:127.0.0.1:8550 pi \
  'sudo pi-wifi-sensing/csi_motion/csi_motion.py --iface wlan0'
```

브라우저에서 http://localhost:8550 을 연다. 처음 10초는 기준선을 잡는 시간이니
움직이지 않는다.

- 대시보드 없이 상태만 보려면 `--text --http 0`을 붙인다.
- 빌드한 대시보드를 다른 곳에 두었다면 `--web <디렉터리>`로 지정한다.
- 초당 상태와 움직임 이벤트는 Pi의 `pi-wifi-sensing/data/csi.db`(SQLite)에 30일
  동안 쌓인다. 끄려면 `--no-db`, 보관 기간은 `--keep-days`.
- Tailscale 같은 사설망에서 바로 보려면 `--bind <Pi의 사설망 주소>`로 띄운다.
- 수집한 패킷을 저장하려면 `--record csi.pcap`, 나중에 다시 보려면 `--pcap csi.pcap`.

화면 구성:

- 타일: 움직임 상태, 점수 비율, 초당 CSI 프레임 수, RSSI
- 움직임 점수(최근 60초): 정지 기준선 대비 비율, 임계값, 움직임 구간
- 서브캐리어 진폭과 위상: 최신 프레임과 10초 평균
- 진폭 편차 히트맵: 프레임별 진폭 변화
- 움직임 이벤트와 수신 스트림 표
- 기록 화면(헤더의 `기록`): 1시간~7일 동안의 점수 추이와 움직임 이벤트

옵션과 분석 방식은 [csi_motion/README.md](csi_motion/README.md)에 있다. Pi
스크립트의 세부 동작은 [scripts/README.md](scripts/README.md)에 있다.

### 원래대로 돌리기

```bash
~/nexmon-test/restore.sh    # 또는 재부팅
```

순정 드라이버와 펌웨어로 돌아가고 `wlan0`이 다시 공유기에 연결된다.

## 동작 원리

Wi-Fi(OFDM)는 한 채널을 수십~수백 개의 서브캐리어로 나눠 보낸다. 수신기는 매
프레임마다 서브캐리어별로 신호가 얼마나 약해지고 위상이 돌았는지(CSI)를 계산한다.
공간에 사람이 움직이면 반사 경로가 바뀌어 이 값이 흔들린다. 일반 드라이버는 CSI를
밖으로 내주지 않으므로, nexmon으로 Broadcom 칩 펌웨어를 패치해 CSI를 UDP로
꺼낸다. `csi_motion.py`는 서브캐리어 진폭의 이동 분산을 정지 상태 기준선과 비교해
비율이 임계값(기본 2배)을 넘으면 움직임으로 판단한다.

## 테스트 환경

- Raspberry Pi 4 Model B
- Debian 13 (Raspberry Pi OS), 커널 `6.18.60+rpt-rpi-v8`
- 펌웨어 7.45.189 (bcm43455c0, nexmon_csi)
- 5 GHz 36/80 채널에서 초당 약 35~40개 CSI 패킷 수신

## 참고

- CSI 수집 중에는 `wlan0`이 공유기에 연결되어 있지 않다. 유선으로 접속해서 쓴다.
- 149~165번처럼 일부 채널에서만 CSI가 들어오지 않으면 Wi-Fi 국가를 확인한다. 대시보드
  아래쪽에 지금 국가와 바꾸는 방법이 나온다.
- 모든 변경은 휘발성이다. 재부팅하면 순정 상태로 돌아온다.
- `csi_motion.py`는 Python 3 표준 라이브러리만 쓴다. Pi에 따로 설치할 것이 없다.
- Pi 없이 대시보드를 보려면 합성 데이터를 만든다:
  `csi_motion/synth_pcap.py demo.pcap && csi_motion/csi_motion.py --pcap demo.pcap`.
  대시보드 개발 방법은 [web/README.md](web/README.md)에 있다.
- 커널 6.18 드라이버는 upstream에 아직 반영되지 않았다. PR용 영어 브랜치는
  [XIYO/nexmon](https://github.com/XIYO/nexmon)의 `feat/kernel-6.18`이다.

## 라이선스

이 실험에서 직접 작성한 코드는 [Apache License 2.0](LICENSE)을 따른다.

| 대상 | 라이선스 |
|---|---|
| 이 저장소 (`csi_motion/`, `web/`, `scripts/`, `firmware/`, `setup.sh`, 문서) | Apache-2.0 |
| `nexmon/patches/driver/brcmfmac_6.18.y-nexmon` (드라이버) | GPL-2.0 (Linux 커널 brcmfmac에서 파생) |
| 그 밖의 `nexmon/`, `nexmon_csi/` | 각 원본 저장소의 조건 (nexmon은 GPL-3.0) |
