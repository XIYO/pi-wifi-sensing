# Raspberry Pi 4

`csi.py`는 라즈베리파이 4의 Wi-Fi(BCM43455c0)에서 CSI 수집을 켜고 끈다. 순정 커널,
순정 드라이버(brcmfmac)를 그대로 쓰고 Wi-Fi 펌웨어만 바꿔 끼운다. Python 3 표준
라이브러리와 `iw`만 쓰므로 Pi에서 빌드하거나 설치할 것이 없다.

```bash
sudo devices/rpi4/csi.py on                        # 지금 연결의 채널과 BSSID로
sudo devices/rpi4/csi.py on -c 149/80 -m <BSSID>   # 직접 지정
sudo devices/rpi4/csi.py status                    # 펌웨어, 채널, 국가
sudo devices/rpi4/csi.py off                       # 순정으로 되돌리기 (재부팅해도 된다)
devices/rpi4/csi.py params -c 149/80 -m <BSSID>    # CSI 설정값만 출력
```

CSI 펌웨어는 기본으로 저장소의 `out/brcmfmac43455-sdio.bin`을 쓴다. 다른 파일은
`--fw`로 지정한다.

## `on`이 하는 일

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

중간에 실패하면 순정 펌웨어로 되돌린다. 바뀌는 것은 `/run`과 `/sys`뿐이라 재부팅해도
순정으로 돌아온다.

## `off`가 하는 일

1. `firmware_class.path`를 지우고 brcmfmac을 다시 올린다.
2. 순정 펌웨어가 올라왔는지 확인한다.
3. `wlan0`을 NetworkManager에 돌려주고 다시 연결될 때까지 기다린다.

## 펌웨어에 명령을 보내는 방법

nexmon의 `nexutil` 대신 순정 드라이버의 vendor 명령을 쓴다.

```
iw dev wlan0 vendor recv 0x001018 0x1 <헤더와 데이터를 0xNN 바이트로>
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

## 테스트

```bash
cd devices/rpi4 && python3 -m unittest test_csi
```

CSI 설정값이 nexmon_csi `makecsiparams`(`1232edf`)의 출력과 바이트 단위로 같은지,
vendor 명령의 헤더와 응답 해석이 맞는지 확인한다.
