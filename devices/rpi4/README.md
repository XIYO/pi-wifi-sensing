# Raspberry Pi 4

`csi.py`는 라즈베리파이 4의 Wi-Fi(BCM43455c0)에서 CSI 수집을 켜고 끈다. 순정 커널과
순정 드라이버(brcmfmac)를 그대로 쓰고 Wi-Fi 펌웨어만 바꿔 끼운다. Python 3 표준
라이브러리, `iw`, NetworkManager만 쓰므로 Pi에서 빌드하거나 설치할 것이 없다.
보통은 저장소 루트의 `run.sh`가 ssh로 `csi.py run`을 실행한다.

```bash
cd ~/pi-wifi-sensing
sudo devices/rpi4/csi.py run                       # 켜기, 대시보드, Ctrl-C로 끄기
sudo devices/rpi4/csi.py run --listen tailscale    # 대시보드를 Pi의 Tailscale 주소에도
sudo devices/rpi4/csi.py on                        # 지금 연결의 채널과 BSSID로 켜기
sudo devices/rpi4/csi.py on -c 149/80 -m <BSSID>   # 직접 지정
sudo devices/rpi4/csi.py status                    # 펌웨어, 채널, 국가
sudo devices/rpi4/csi.py off                       # 순정으로 되돌리기 (재부팅해도 된다)
```

CSI 펌웨어는 기본으로 저장소의 `out/brcmfmac43455-sdio.bin`을 쓴다. 다른 파일은
`--fw`로 지정한다.

## `on`이 하는 일

먼저 확인하는 것:
- **Wi-Fi로 접속된 Pi인지:** 기본 경로나 ssh 연결이 `wlan0`을 지나면 거부한다. CSI를 켜면
  `wlan0`이 네트워크에서 빠져 Pi와 연결이 끊긴다. Pi에 직접 키보드를 연결해 쓸 때만
  `--force`로 넘어간다.
- **이미 켜져 있는지:** 켜져 있으면 그대로 둔다. `-c`와 `-m`을 주면 드라이버를 다시 올리지
  않고 채널과 송신기만 바꾼다.

그다음 순서:
1. **펌웨어 준비:** CSI 펌웨어를 `/run/pi-wifi-sensing/fw/brcm/`(tmpfs)에 두 이름으로
   복사한다.
   - 보드 전용 이름: `brcmfmac43455-sdio.raspberrypi,4-model-b.bin`
   - 일반 이름: `brcmfmac43455-sdio.bin`

   드라이버는 보드 전용 이름을 먼저 찾는다. 순정 `/lib/firmware/brcm`에도 그 이름의
   링크가 있어서, 일반 이름만 두면 순정 펌웨어가 올라간다.
2. **드라이버 다시 올리기:** `firmware_class.path`를 그 폴더로 지정하고, NetworkManager에서
   `wlan0`을 떼고, brcmfmac을 다시 올린다.
   - 지정한 폴더에 없는 파일(nvram, `clm_blob`)은 순정 `/lib/firmware`에서 읽는다.
   - 펌웨어는 드라이버가 올라올 때 한 번만 읽으므로, `wlan0`이 생기면 경로를 바로
     지운다.
3. **펌웨어 확인:** 펌웨어 버전이 7.45.189인지 확인한다.
4. **CSI 설정:** `wlan0`을 올린 뒤 CSI 설정(ioctl 500)과 모니터 모드(ioctl 108)를 보낸다.
   - nexmon_csi는 무선이 켜져 있어야 CSI 설정을 받는다.
   - 모니터 모드가 꺼져 있으면 CSI가 하나도 오지 않는다. 켠 상태에서 초당 10~14개
     오던 것이, 모니터 모드만 끄자 30초 동안 0개였다.
5. **채널 확인:** 채널을 다시 읽어 요청한 채널인지 확인한다.
   - nexmon_csi는 채널을 옮기지 못해도 오류를 내지 않는다. Wi-Fi 국가의 규정이 그
     채널을 막으면 다른 채널에 머물고, CSI는 하나도 오지 않는다.
   - 채널이 다르면 순정으로 되돌리고 국가를 확인하라는 메시지와 함께 멈춘다.

실패하거나 도중에 Ctrl-C, ssh 끊김, kill이 오면 순정 펌웨어로 되돌린다. 되돌리는
동안의 Ctrl-C는 무시한다. 한 단계가 실패해도 나머지 단계는 끝까지 한다. 바뀌는 것은
`/run`과 `/sys`뿐이라 재부팅해도 순정으로 돌아온다. `on`, `off`, `run`은
`/run/pi-wifi-sensing.lock`으로 한 번에 하나만 돈다.

## `off`가 하는 일

CSI가 켜져 있지 않으면 아무것도 하지 않는다. 켜져 있으면:
1. `firmware_class.path`를 지우고 brcmfmac을 다시 올린다.
2. 순정 펌웨어가 올라왔는지 확인한다.
3. `wlan0`을 NetworkManager에 돌려주고 다시 연결될 때까지 기다린다.

## `run`이 하는 일

`on`, 그다음 `csi_motion.py --iface wlan0`(대시보드 127.0.0.1:8550), 그다음 `off`다.
Ctrl-C로 끝나든 ssh 연결이 끊겨 끝나든 `off`는 Pi에서 실행된다. 앞선 세션이 남긴
`csi_motion`이 8550 포트를 잡고 있으면 먼저 멈춘다.

대시보드는 `127.0.0.1`에서만 열려 SSH 터널로 본다. `--listen ADDR`를 주면 그 IPv4 주소에서도
연다. `--listen tailscale`은 Pi의 Tailscale 주소(`tailscale ip -4`)다. 다른 기기에서 터널 없이
Pi로 바로 붙을 때 쓴다. 대시보드에는 비밀번호가 없으니 Tailscale처럼 나만 들어오는 망의
주소에만 연다. 주소는 켜기 전에 확인하므로, Tailscale이 꺼져 있으면 아무것도 바꾸지 않고 멈춘다.

`csi_motion`은 sudo로 실행돼도 패킷 소켓을 연 뒤 sudo를 실행한 사용자로 권한을 내린다.
그래서 기록 파일(`data/csi.db`)은 그 사용자의 것이다.

## 펌웨어에 명령을 보내는 방법

nexmon의 `nexutil` 대신 순정 드라이버의 vendor 명령을 쓴다.

```
sudo iw dev wlan0 vendor recv 0x001018 0x1 <헤더와 데이터를 0xNN 바이트로>
```

- **헤더:** `{u32 cmd, i32 len, u32 offset=20, u32 set, u32 magic=0}`. 리틀 엔디언이다.
  - 설정(set=1)일 때 `len`은 데이터 길이다. 드라이버가 이 값만큼 펌웨어에 넘긴다.
  - 읽기(`WLC_GET_VAR`, 262)일 때 데이터는 변수 이름과 NUL이다.
- **응답:** netlink 속성으로 온다. 종류 2가 데이터다.

**CSI 설정값(34바이트):**

| 필드 | 형식 |
|---|---|
| chanspec | u16 |
| 수집 켜기 | u8 |
| 공간 스트림 마스크와 코어 마스크 | u8 (`nss << 4 \| core`) |
| 첫 바이트 필터 사용, 첫 바이트 | u8, u8 |
| MAC 필터 개수 | u16 |
| 송신 MAC 필터 4개 | 6바이트씩 |
| 추출 간격 | u16, µs |

chanspec은 d11ac 형식이다: 대역(5 GHz 0xc000) | 대역폭(20/40/80 MHz 0x1000/0x1800/0x2000)
| 제어 채널 위치 << 8 | 중심 채널. 예를 들어 149/80은 0xe09b다.

## `firmware_class.path` 지우기

빈 문자열을 쓰면 아무것도 바뀌지 않는다. 개행은 경로의 일부로 남는다. 첫 바이트가
NUL이어야 지워진다.

## 시험 범위

Raspberry Pi 4 Model B, 커널 6.18.60, 5 GHz 149/80과 36/80에서 시험했다. Pi 3B+, CM4,
Pi 5도 같은 칩이지만 시험하지 않았다. 다른 보드에서는 경고를 낸다. 맞지 않는 펌웨어가
올라오면 버전 확인에서 걸려 순정으로 돌아간다.

## 테스트

```bash
cd devices/rpi4 && python3 -m unittest test_csi
```

CSI 설정값이 nexmon_csi `makecsiparams`(`1232edf`)의 출력과 바이트 단위로 같은지,
vendor 명령의 헤더와 응답 해석, `iw`·`ss`·`ip` 출력 해석이 맞는지 확인한다.
