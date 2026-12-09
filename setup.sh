#!/bin/bash
# pi-wifi-sensing setup
#
#   ./setup.sh firmware   build the nexmon_csi firmware in Docker (any host)
#   ./setup.sh web        build the dashboard into out/web (Vite+ or pnpm)
#   ./setup.sh pi         build the driver and tools on the Pi and lay out
#                         everything in $NEXMON_TEST (default ~/nexmon-test)
#
# Nothing is installed permanently. See README.md.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")" && pwd)
NX=$ROOT/nexmon
CSI=$ROOT/nexmon_csi
OUT=$ROOT/out
T=${NEXMON_TEST:-$HOME/nexmon-test}
FW=brcmfmac43455-sdio.bin

die() { echo "setup: $*" >&2; exit 1; }

check_submodules() {
  [ -f "$NX/patches/driver/brcmfmac_6.18.y-nexmon/core.c" ] &&
  [ -f "$CSI/Makefile.rpi" ] ||
    die "submodules missing: git submodule update --init"
}

cmd_firmware() {
  check_submodules
  command -v docker >/dev/null || die "docker not found"
  work=$(mktemp -d "${TMPDIR:-/tmp}/nexmon-build.XXXXXX")
  trap 'rm -rf "$work"' EXIT
  # the build writes into the tree: use a scratch copy with nexmon_csi at
  # the path nexmon expects
  rsync -a --exclude .git "$NX/" "$work/"
  rsync -a --exclude .git "$CSI/" "$work/patches/bcm43455c0/7_45_189/nexmon_csi/"
  docker build --platform linux/386 -t nexmon-build-i386 "$ROOT/firmware"
  docker run --rm --platform linux/386 -v "$work:/work/nexmon" \
    -v "$ROOT/firmware:/tools:ro" \
    -e GIT_VERSION="$(git -C "$CSI" rev-parse --short HEAD)" nexmon-build-i386 \
    bash /tools/build-fw.sh
  mkdir -p "$OUT"
  cp "$work/patches/bcm43455c0/7_45_189/nexmon_csi/$FW" "$OUT/$FW"
  echo "firmware: $OUT/$FW"
}

cmd_web() {
  cd "$ROOT/web"
  if command -v vp >/dev/null; then
    vp install --frozen-lockfile
    vp build
  elif command -v pnpm >/dev/null; then
    pnpm install --frozen-lockfile
    pnpm exec vp build
  else
    die "Vite+ (vp) or pnpm not found: install Vite+ (https://viteplus.dev), or build on another host and copy out/web"
  fi
  echo "dashboard: $OUT/web"
}

cmd_pi() {
  check_submodules
  grep -q "Raspberry Pi 4" /proc/device-tree/model 2>/dev/null ||
    echo "setup: warning: tested on a Raspberry Pi 4 only" >&2
  case $(uname -r) in 6.18.*) ;; *) die "kernel $(uname -r): the driver is for 6.18";; esac
  [ -d "/lib/modules/$(uname -r)/build" ] ||
    die "kernel headers missing: sudo apt install linux-headers-$(uname -r) build-essential"
  [ -f "$OUT/$FW" ] ||
    die "$OUT/$FW missing: run ./setup.sh firmware (here or on another host, then copy out/)"

  local drv=$NX/patches/driver/brcmfmac_6.18.y-nexmon
  mkdir -p "$T/mod" "$T/bin" "$T/fw-csi/brcm"
  make -C "/lib/modules/$(uname -r)/build" M="$drv" -j"$(nproc)" modules
  cp "$drv/brcmfmac.ko" "$drv/cyw/brcmfmac-cyw.ko" "$drv/wcc/brcmfmac-wcc.ko" \
     "$drv/bca/brcmfmac-bca.ko" "$T/mod/"
  make -C "$NX/utilities/nexutil" nexutil
  cp "$NX/utilities/nexutil/nexutil" "$T/bin/"
  make -C "$CSI/utils/makecsiparams"
  cp "$CSI/utils/makecsiparams/makecsiparams" "$T/bin/"
  cp "$ROOT"/scripts/{load,restore,csi-start}.sh "$T/"
  # the driver asks for the board-specific name first
  cp "$OUT/$FW" "$T/fw-csi/brcm/$FW"
  cp "$OUT/$FW" "$T/fw-csi/brcm/brcmfmac43455-sdio.raspberrypi,4-model-b.bin"
  [ -f "$OUT/web/index.html" ] ||
    echo "setup: warning: dashboard not built: ./setup.sh web (here or on another host, then copy out/web)" >&2
  echo "ready: $T"
}

case ${1:-} in
  firmware) cmd_firmware ;;
  web)      cmd_web ;;
  pi)       cmd_pi ;;
  *) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
