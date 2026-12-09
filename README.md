# pi-wifi-sensing

라즈베리파이 4의 내장 Wi-Fi로 사람의 움직임을 감지하는 실험이다. 카메라나 별도
센서 없이, 공유기가 보내는 Wi-Fi 신호의 채널 상태 정보(CSI, Channel State
Information)가 사람의 움직임에 따라 흔들리는 정도를 보고 움직임을 판단한다.
결과는 브라우저 대시보드로 실시간으로 볼 수 있다.

![csi_motion 대시보드](docs/dashboard.png)

## 구성

| 경로 | 내용 |
|---|---|
| `csi_motion/` | CSI 수집, 움직임 감지, 대시보드 서버 (Python 표준 라이브러리만 사용) |
| `web/` | 대시보드 화면 소스 (Svelte 5, Vite+, Skeleton, Tailwind) |
| `devices/rpi4/` | 라즈베리파이 4에서 CSI를 켜고 끄는 `csi.py` |
| `firmware/` | 펌웨어 빌드용 i386 Docker 환경 |
| `build.sh` | 펌웨어와 대시보드를 `out/`에 빌드 |

Pi는 순정 커널과 드라이버를 그대로 쓰고, Wi-Fi 칩의 펌웨어만 CSI를 내보내는
펌웨어로 잠시 바꿔 끼운다. 그 펌웨어는 TU Darmstadt SEEMOO Lab의
[nexmon](https://github.com/seemoo-lab/nexmon)과
[nexmon_csi](https://github.com/seemoo-lab/nexmon_csi)로 만든다. 이 저장소에는 그
소스를 넣지 않는다. `build.sh`가 빌드할 때 고정된 커밋을 받아 온다.

## 준비물

- Raspberry Pi 4 Model B, Raspberry Pi OS (Debian 13)
- Pi의 유선 연결 (CSI 수집 중에는 Wi-Fi 연결이 끊긴다)
- 빌드할 컴퓨터: Docker와 [Vite+](https://viteplus.dev) (`vp`) 또는 pnpm. Mac(Apple
  silicon 포함)이나 x86 Linux
- 감지에 쓸 Wi-Fi 공유기 (Pi와 같은 공간)

## 설치

### 1. 빌드 (빌드할 컴퓨터)

```bash
git clone https://github.com/XIYO/pi-wifi-sensing.git
cd pi-wifi-sensing
./build.sh
```

- **펌웨어:** nexmon과 nexmon_csi에서 빌드에 쓰는 부분(약 530MB)만 `.cache/`에
  받는다. i386 Debian 컨테이너에서 bcm43455c0 7.45.189용 CSI 펌웨어를 빌드해
  `out/brcmfmac43455-sdio.bin`에 둔다.
  - nexmon의 빌드 도구가 x86 툴체인과 Python 2를 써서 컨테이너가 필요하다.
  - Apple silicon에서는 에뮬레이션으로 1~2분 걸린다.
  - nexmon은 빌드 정보를 nexmon.org로 보내는데, 이 빌드에서는 그 전송을 끈다.
- **대시보드:** `web/`을 `out/web`에 빌드한다. 정적 파일이라 Pi에 Node.js가 없어도 된다.

따로 빌드하려면 `./build.sh firmware`, `./build.sh web`을 쓴다.

### 2. Pi로 옮기기

```bash
ssh pi git clone https://github.com/XIYO/pi-wifi-sensing.git
rsync -a out/ pi:pi-wifi-sensing/out/
```

Pi에 따로 설치할 것은 없다. Python 3과 `iw`는 Raspberry Pi OS에 들어 있다.

### 3. Wi-Fi 국가 (Pi, 한 번)

```bash
sudo raspi-config nonint do_wifi_country KR   # 실제 위치의 국가 코드
```

국가가 실제 위치와 다르면 일부 채널에서 CSI가 들어오지 않는다. 예를 들어 GB로
두면 149~165번 채널이 막힌다 ([이유](csi_motion/README.md#wi-fi-국가)).

## 사용

### CSI 켜기 (Pi)

Pi의 `wlan0`이 공유기에 연결된 상태에서 실행한다.

```bash
sudo pi-wifi-sensing/devices/rpi4/csi.py on
```

- 지금 연결된 채널과 공유기 주소(BSSID)를 읽어, 그 공유기가 보내는 프레임의 CSI를 켠다.
- 다른 채널이나 공유기를 쓰려면 `-c 149/80 -m <BSSID>`를 붙인다.
- 켜면 Wi-Fi 연결은 끊긴다.
- 하는 일과 확인하는 것은 [devices/rpi4/README.md](devices/rpi4/README.md)에 있다.

### 대시보드 보기

다른 컴퓨터에서 SSH 터널과 함께 실행한다. Ctrl-C로 둘 다 끝난다.

```bash
ssh -t -L 8550:127.0.0.1:8550 pi \
  'sudo pi-wifi-sensing/csi_motion/csi_motion.py --iface wlan0'
```

브라우저에서 http://localhost:8550 을 연다. 처음 10초는 기준선을 잡는 시간이니
움직이지 않는다.

- 대시보드 없이 상태만 보려면 `--text --http 0`을 붙인다.
- 초당 상태와 움직임 이벤트는 Pi의 `pi-wifi-sensing/data/csi.db`(SQLite)에 30일
  동안 쌓인다. 끄려면 `--no-db`, 보관 기간은 `--keep-days`.
- Tailscale 같은 사설망에서 바로 보려면 `--bind <Pi의 사설망 주소>`로 띄운다.
- 수집한 패킷을 저장하려면 `--record csi.pcap`, 나중에 다시 보려면 `--pcap csi.pcap`.

옵션과 분석 방식은 [csi_motion/README.md](csi_motion/README.md)에 있다.

### 끄기 (Pi)

```bash
sudo pi-wifi-sensing/devices/rpi4/csi.py off    # 또는 재부팅
```

순정 펌웨어로 돌아가고 `wlan0`이 다시 공유기에 연결된다.

## 동작 원리

Wi-Fi(OFDM)는 한 채널을 수십~수백 개의 서브캐리어로 나눠 보낸다. 수신기는 매
프레임마다 서브캐리어별로 신호가 얼마나 약해지고 위상이 돌았는지(CSI)를 계산한다.
공간에 사람이 움직이면 반사 경로가 바뀌어 이 값이 흔들린다.

일반 펌웨어는 CSI를 밖으로 내주지 않는다. 그래서 nexmon_csi로 패치한 펌웨어가
CSI를 UDP로 꺼낸다. `csi_motion.py`는 서브캐리어 진폭의 이동 분산을 정지 상태
기준선과 비교해, 비율이 임계값(기본 2배)을 넘으면 움직임으로 판단한다.

## 테스트 환경

- Raspberry Pi 4 Model B
- Debian 13 (Raspberry Pi OS), 커널 `6.18.60+rpt-rpi-v8`, 순정 brcmfmac
- CSI 펌웨어 7.45.189 (bcm43455c0, nexmon_csi `1232edf`)
- 5 GHz 36/80과 149/80에서 초당 약 10~12개 CSI 패킷. 대부분 공유기 비콘이라,
  공유기가 보내는 트래픽이 많으면 늘어난다.

## 참고

- CSI 수집 중에는 `wlan0`이 공유기에 연결되어 있지 않다. 유선으로 접속해서 쓴다.
- 모든 변경은 휘발성이다. 재부팅하면 순정 상태로 돌아온다. `/lib/firmware`와
  `/lib/modules`는 건드리지 않는다.
- Pi 없이 대시보드를 보려면 합성 데이터를 만든다:
  `csi_motion/synth_pcap.py demo.pcap && csi_motion/csi_motion.py --pcap demo.pcap`.
  대시보드 개발 방법은 [web/README.md](web/README.md)에 있다.
- 처음에는 커널 6.18용 nexmon 드라이버를 직접 빌드해 썼다. 순정 드라이버로 충분해서
  지금은 쓰지 않는다. 그 드라이버는 [XIYO/nexmon](https://github.com/XIYO/nexmon)의
  `feat/kernel-6.18`에 있다.

## 라이선스

이 저장소의 코드는 [Apache License 2.0](LICENSE)을 따른다.

| 대상 | 라이선스 |
|---|---|
| 이 저장소 (`csi_motion/`, `web/`, `devices/`, `firmware/`, `build.sh`, 문서) | Apache-2.0 |
| nexmon (빌드할 때 받음) | GPL-3.0 |
| nexmon_csi (빌드할 때 받음) | 원본 저장소의 조건 |
| Broadcom/Cypress 원본 펌웨어 | 제조사 약관 |

**이 저장소는 펌웨어를 배포하지 않는다.** 제조사 약관은 원본 펌웨어를 수정하지 않은
상태로만 배포하도록 허락한다. 그래서 `build.sh`가 각자의 컴퓨터에서 원본 펌웨어에
nexmon_csi 패치를 적용한다. 빌드한 펌웨어(`out/`)는 다른 사람에게 배포하지 않는다.

`devices/rpi4/csi.py`의 CSI 설정값은 nexmon_csi의 `makecsiparams`를 옮긴 것이 아니다.
설정 구조체의 형식을 보고 새로 작성했고, 결과가 바이트 단위로 같은지는 테스트로 확인한다.

nexmon_csi를 써서 논문을 낸다면 [nexmon_csi README](https://github.com/seemoo-lab/nexmon_csi#extract-from-our-license)가
요구하는 대로 nexmon 프로젝트와 다음 논문을 인용한다: Francesco Gringoli, Matthias Schulz,
Jakob Link, Matthias Hollick. "Free Your CSI: A Channel State Information Extraction
Platform For Modern Wi-Fi Chipsets." WiNTECH 2019.
