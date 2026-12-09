# pi-wifi-sensing

라즈베리파이 4의 내장 Wi-Fi로 사람의 움직임을 감지하는 실험이다. 카메라나 별도
센서 없이, 공유기가 보내는 Wi-Fi 신호의 채널 상태 정보(CSI, Channel State
Information)가 사람의 움직임에 따라 흔들리는 정도를 보고 움직임을 판단한다.
결과는 브라우저 대시보드로 실시간으로 볼 수 있다.

![csi_motion 대시보드](docs/dashboard.png)

## 구성

| 경로 | 내용 |
|---|---|
| `run.sh` | 빌드, Pi로 복사, 실행. 이 컴퓨터(Mac이나 x86 Linux)에서 실행한다 |
| `devices/rpi4/` | Pi 4에서 CSI를 켜고 끄는 `csi.py` |
| `csi_motion/` | CSI 수집, 움직임 감지, 대시보드 서버 (Python 표준 라이브러리만 사용) |
| `web/` | 대시보드 화면 소스 (Svelte 5, Vite+, Skeleton, Tailwind) |
| `firmware/` | 펌웨어 빌드용 i386 Docker 환경 |

Pi는 순정 커널과 드라이버를 그대로 쓴다. CSI를 받는 동안만 Wi-Fi 칩의 펌웨어를 CSI를
내보내는 펌웨어로 바꿔 끼운다. 그 펌웨어는 TU Darmstadt SEEMOO Lab의
[nexmon](https://github.com/seemoo-lab/nexmon)과
[nexmon_csi](https://github.com/seemoo-lab/nexmon_csi)로 만든다. 이 저장소에는 그
소스를 넣지 않고, `run.sh`가 빌드할 때 고정된 커밋에서 필요한 부분만 받는다.

## 준비물

**Pi**
- Raspberry Pi 4 Model B, Raspberry Pi OS Bookworm 이후 (NetworkManager를 쓰는 판)
- **유선 연결:** CSI를 받는 동안 Wi-Fi는 공유기에서 끊긴다. Wi-Fi로만 접속된 Pi에서는
  `csi.py`가 켜기를 거부한다.
- **Wi-Fi는 감지에 쓸 공유기에 연결해 둔다.** 그 연결에서 채널과 공유기 주소를 읽는다.
- **Wi-Fi 국가는 실제 위치로 맞춘다:** `sudo raspi-config nonint do_wifi_country KR`.
  다르면 일부 채널에서 CSI가 들어오지 않는다. 예를 들어 GB로 두면 149~165번 채널이
  막힌다 ([이유](csi_motion/README.md#wi-fi-국가)).
- 따로 설치할 것은 없다. Python 3, `iw`, NetworkManager는 Raspberry Pi OS에 들어 있다.
  `rsync`가 없으면 `sudo apt install rsync`.

**이 컴퓨터 (Mac이나 x86 Linux)**
- Docker (실행 중이어야 한다)
- [Vite+](https://viteplus.dev) (`vp`) 또는 pnpm
- ssh로 Pi에 접속해 sudo를 쓸 수 있을 것

## 실행

```bash
git clone https://github.com/XIYO/pi-wifi-sensing.git
cd pi-wifi-sensing
./run.sh pi@raspberrypi.local
```

`pi@raspberrypi.local` 자리에는 ssh로 Pi에 접속할 때 쓰는 주소를 쓴다.
`~/.ssh/config`의 Host 이름도 된다. 이 한 줄이 하는 일:

1. 펌웨어와 대시보드가 없으면 빌드해 `out/`에 둔다. 처음 한 번이고, Apple silicon에서
   2분 안팎 걸린다.
2. Pi의 `~/pi-wifi-sensing`에 코드와 `out/`을 복사한다.
3. Pi에서 CSI를 켠다. 지금 Wi-Fi 연결의 채널과 공유기 주소를 쓴다.
4. 대시보드를 SSH 터널로 띄우고 브라우저에서 http://127.0.0.1:8550 을 연다.

**Ctrl-C를 누르면 Pi가 CSI를 끄고** 순정 펌웨어로 돌아가 공유기에 다시 연결한다.
ssh 연결이 끊겨도 Pi가 스스로 끈다. 처음 10초는 기준선을 잡는 시간이니 움직이지 않는다.

- 다른 채널이나 공유기: `./run.sh <pi> -c 149/80 -m <BSSID>`
- 이 컴퓨터의 8550 포트를 이미 쓰고 있으면: `PORT=8551 ./run.sh <pi>`
- 다른 기기에서 Tailscale로 Pi에 바로 붙기: `./run.sh <pi> --listen tailscale`. Pi의 Tailscale
  주소(`tailscale ip -4`)로 `http://<그 주소>:8550`을 연다. 대시보드에는 비밀번호가 없으니
  Tailscale처럼 나만 들어오는 망의 주소에만 연다.
- 빌드만: `./run.sh build`. 복사만: `./run.sh install <pi>`

### Pi에서 직접

```bash
cd ~/pi-wifi-sensing
sudo devices/rpi4/csi.py run                      # 켜기, 대시보드(127.0.0.1:8550), Ctrl-C로 끄기
sudo devices/rpi4/csi.py run --listen tailscale   # 대시보드를 Pi의 Tailscale 주소에도 연다
sudo devices/rpi4/csi.py status                   # 펌웨어, 채널, 국가
```

`on`과 `off`로 따로 켜고 끌 수도 있다. 하는 일과 확인하는 것은
[devices/rpi4/README.md](devices/rpi4/README.md)에 있다.

### 기록과 옵션

- 초당 상태와 움직임 이벤트는 Pi의 `~/pi-wifi-sensing/data/csi.db`(SQLite)에 30일
  동안 쌓이고, 대시보드 헤더의 `기록`에서 본다.
- 분석 옵션과 방식은 [csi_motion/README.md](csi_motion/README.md)에 있다.
- Pi 없이 대시보드를 보려면 합성 데이터를 만든다:
  `csi_motion/synth_pcap.py demo.pcap && csi_motion/csi_motion.py --pcap demo.pcap`.
  대시보드 개발 방법은 [web/README.md](web/README.md)에 있다.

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
- 5 GHz 149/80과 36/80
- 초당 CSI 패킷 수는 공유기의 트래픽에 따라 다르다. 비콘만 있으면 약 10개이고,
  공유기가 다른 기기와 주고받는 트래픽이 있을 때 35~40개까지 받았다.

## 참고

- 모든 변경은 휘발성이다. 재부팅하면 순정 상태로 돌아온다. `/lib/firmware`와
  `/lib/modules`는 건드리지 않는다.
- 지우려면 Pi의 `~/pi-wifi-sensing`과 이 컴퓨터의 `.cache/`(빌드에 쓴 소스), `out/`을
  지운다.
- 처음에는 커널 6.18용 nexmon 드라이버를 직접 빌드해 썼다. 순정 드라이버로 충분해서
  지금은 쓰지 않는다. 그 드라이버는 [XIYO/nexmon](https://github.com/XIYO/nexmon)의
  `feat/kernel-6.18`에 있다.

## 라이선스

이 저장소의 코드는 [Apache License 2.0](LICENSE)을 따른다.

| 대상 | 라이선스 |
|---|---|
| 이 저장소 (`run.sh`, `devices/`, `csi_motion/`, `web/`, `firmware/`, 문서) | Apache-2.0 |
| nexmon (빌드할 때 받음) | GPL-3.0 |
| nexmon_csi (빌드할 때 받음) | 원본 저장소의 조건 |
| Broadcom/Cypress 원본 펌웨어 | 제조사 약관 |

**이 저장소는 펌웨어를 배포하지 않는다.** 제조사 약관은 원본 펌웨어를 수정하지 않은
상태로만 배포하도록 허락한다. 그래서 `run.sh`가 각자의 컴퓨터에서 원본 펌웨어에
nexmon_csi 패치를 적용한다. 빌드한 펌웨어(`out/`)는 다른 사람에게 배포하지 않는다.

`devices/rpi4/csi.py`의 CSI 설정값은 nexmon_csi의 `makecsiparams`를 옮긴 것이 아니다.
설정 구조체의 형식을 보고 새로 작성했고, 결과가 바이트 단위로 같은지는 테스트로 확인한다.

nexmon_csi를 써서 논문을 낸다면 [nexmon_csi README](https://github.com/seemoo-lab/nexmon_csi#extract-from-our-license)가
요구하는 대로 nexmon 프로젝트와 다음 논문을 인용한다: Francesco Gringoli, Matthias Schulz,
Jakob Link, Matthias Hollick. "Free Your CSI: A Channel State Information Extraction
Platform For Modern Wi-Fi Chipsets." WiNTECH 2019.
