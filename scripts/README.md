# Pi 스크립트

라즈베리파이 4, 커널 6.18에서 nexmon brcmfmac 드라이버와 CSI 펌웨어를 올리고
내리는 스크립트다. `../setup.sh pi`가 드라이버, 도구, 펌웨어와 함께
`~/nexmon-test`에 복사한다.

영구적으로 설치되는 것은 없다. `/lib/modules`와 `/lib/firmware`는 건드리지
않는다. 스크립트는 테스트 디렉터리에서 `insmod`로 모듈을 로드하고,
`firmware_class.path`를 패치된 펌웨어가 있는 디렉터리로 지정한다. 또한 벤더
모듈용 `install` 규칙을 tmpfs인 `/run/modprobe.d`에 추가한다. 재부팅하거나
`restore.sh`를 실행하면 기본 드라이버와 펌웨어로 돌아간다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `load.sh [FW_DIR]` | 로드된 brcmfmac을 테스트 빌드로 교체한다. `FW_DIR`을 주면 그 펌웨어를 쓴다 |
| `csi-start.sh <makecsiparams options>` | CSI 펌웨어로 `load.sh`를 실행하고, `wlan0`을 NetworkManager에서 떼어내고, CSI 추출기를 설정하고, `mon0`을 만든다 |
| `restore.sh` | 기본 드라이버와 펌웨어로 되돌리고 `wlan0`을 다시 관리 상태로 둔다 |

스크립트는 다음 배치를 전제로 한다. 다른 디렉터리를 쓰려면 `NEXMON_TEST`를,
다른 바이너리를 쓰려면 `NEXUTIL`과 `MAKECSIPARAMS`를 설정한다.

```
~/nexmon-test/
  load.sh restore.sh csi-start.sh
  mod/brcmfmac.ko mod/brcmfmac-cyw.ko mod/brcmfmac-wcc.ko mod/brcmfmac-bca.ko
  fw-csi/brcm/brcmfmac43455-sdio.bin
  fw-csi/brcm/brcmfmac43455-sdio.raspberrypi,4-model-b.bin
  bin/nexutil bin/makecsiparams
```

`nexutil`은 `USE_VENDOR_CMD` 없이 빌드한다. nexmon 드라이버는 nexmon ioctl을
netlink로 전달하며, 이를 쓰려면 root 권한이 필요하다.

## 참고

- **CSI 실행 중에는 Wi-Fi가 끊긴다.** CSI 모드에서는 `wlan0`이 액세스 포인트에
  연결되어 있지 않다. Pi에는 이더넷 같은 다른 연결이 필요하다. `csi-start.sh`는
  `wlan0`과 `mon0`만 바꾸고 다른 인터페이스는 건드리지 않는다.
- **`firmware_class.path` 비우기.** `/sys/module/firmware_class/parameters/path`에
  빈 문자열을 쓰면 아무것도 바뀌지 않는다. tee가 0바이트를 쓰므로 기존 경로가
  그대로 남는다. 그래서 스크립트는 NUL 바이트를 쓰고, `restore.sh`는 경로가
  여전히 설정되어 있으면 경고한다.
- **예상 수신율.** 36/80에서 `-m <BSSID>`로 실행했을 때 펌웨어는 초당 약 35~40개의
  CSI 패킷을 보냈고, 3분 캡처 동안 누락은 없었다. 대부분은 주 20 MHz 대역의 레거시
  프레임이었다 (패킷 형식과 특이점은 [../csi_motion](../csi_motion) 참고).
