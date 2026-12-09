#!/bin/bash
# pi-wifi-sensing: build on this computer, sense on a Raspberry Pi 4.
#
#   ./run.sh <pi> [csi options]     build what is missing, copy it to the Pi,
#                                   turn CSI on and open the dashboard. Ctrl-C
#                                   (or a dropped connection) turns CSI off.
#   ./run.sh build [firmware|web]   build into out/ (both by default)
#   ./run.sh install <pi>           only copy the code and out/ to the Pi
#
# <pi> is what you give ssh: user@host, or a Host from ~/.ssh/config.
# csi options go to devices/rpi4/csi.py, e.g. -c 149/80 -m <BSSID>, or
# --listen tailscale to open the dashboard on the Pi's Tailscale address too.
# PORT: dashboard port on this computer (8550). DEST: directory on the Pi,
# relative to the home directory (pi-wifi-sensing).
#
# Run it on a computer with Docker (Mac, x86 Linux), not on the Pi. The
# firmware is built from upstream nexmon and nexmon_csi at fixed commits; only
# the parts the build reads are fetched, into .cache/ (about 530 MB). The
# patched firmware may not be redistributed, so everyone builds their own.
set -euo pipefail

ROOT=$(cd "$(dirname "$0")" && pwd)
OUT=$ROOT/out
CACHE=$ROOT/.cache
FW=brcmfmac43455-sdio.bin
PORT=${PORT:-8550}
DEST=${DEST:-pi-wifi-sensing}

NEXMON_URL=https://github.com/seemoo-lab/nexmon.git
NEXMON_REV=fe7c7481dc15dac1e4fee69576e961982cb0064b
CSI_URL=https://github.com/seemoo-lab/nexmon_csi.git
CSI_REV=1232edf2cf1e7ae0561676c49e4dd4eb22c8a27e
# what the bcm43455c0 7.45.189 build reads from nexmon
NEXMON_DIRS=(
  buildtools/gcc-arm-none-eabi-5_4-2016q2-linux-x86
  buildtools/gcc-nexmon-plugin
  buildtools/b43-v3
  buildtools/flash_patch_extractor
  buildtools/scripts
  firmwares/bcm43455c0
  patches/common
  patches/include
  patches/bcm43455c0/7_45_189
)

WORK=
cleanup() { if [ -n "$WORK" ]; then rm -rf "$WORK"; fi; }
trap cleanup EXIT

die() { echo "run.sh: $*" >&2; exit 1; }
usage() { sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }

need_docker() {
  command -v docker >/dev/null || die "Docker not found"
  docker info >/dev/null 2>&1 || die "Docker is installed but not running"
}

need_vp() {
  command -v vp >/dev/null || command -v pnpm >/dev/null ||
    die "Vite+ (vp) or pnpm not found: https://viteplus.dev"
}

# fetch <dir> <url> <commit> [directories]: shallow, partial, sparse checkout
fetch() {
  local dir=$1 url=$2 rev=$3; shift 3
  if [ "$(git -C "$dir" rev-parse HEAD 2>/dev/null)" != "$rev" ]; then
    rm -rf "$dir"
    mkdir -p "$dir"
    git -C "$dir" init -q
    git -C "$dir" remote add origin "$url"
    [ $# -eq 0 ] || git -C "$dir" sparse-checkout set "$@"
    git -C "$dir" fetch -q --depth 1 --filter=blob:none origin "$rev"
    git -C "$dir" checkout -q FETCH_HEAD
  elif [ $# -gt 0 ]; then
    git -C "$dir" sparse-checkout set "$@"
  fi
}

build_firmware() {
  echo "fetching nexmon ${NEXMON_REV:0:8} and nexmon_csi ${CSI_REV:0:7} into .cache/"
  fetch "$CACHE/nexmon" "$NEXMON_URL" "$NEXMON_REV" "${NEXMON_DIRS[@]}"
  fetch "$CACHE/nexmon_csi" "$CSI_URL" "$CSI_REV"
  WORK=$(mktemp -d "${TMPDIR:-/tmp}/nexmon-build.XXXXXX")
  # the build writes into the tree: use a scratch copy with nexmon_csi at the
  # path nexmon expects
  rsync -a --exclude .git "$CACHE/nexmon/" "$WORK/"
  mkdir -p "$WORK/patches/bcm43455c0/7_45_189"
  rsync -a --exclude .git "$CACHE/nexmon_csi/" "$WORK/patches/bcm43455c0/7_45_189/nexmon_csi/"
  docker build --platform linux/386 -t nexmon-build-i386 "$ROOT/firmware"
  docker run --rm --platform linux/386 --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "$WORK:/work/nexmon" -v "$ROOT/firmware:/tools:ro" -e GIT_VERSION="${CSI_REV:0:7}" \
    nexmon-build-i386 bash /tools/build-fw.sh
  mkdir -p "$OUT"
  cp "$WORK/patches/bcm43455c0/7_45_189/nexmon_csi/$FW" "$OUT/$FW"
  echo "firmware: $OUT/$FW"
}

build_web() {
  cd "$ROOT/web"
  if command -v vp >/dev/null; then
    vp install --frozen-lockfile
    vp build
  else
    pnpm install --frozen-lockfile
    pnpm exec vp build
  fi
  cd "$ROOT"
  echo "dashboard: $OUT/web"
}

cmd_build() {
  case ${1:-all} in
    firmware) need_docker; build_firmware ;;
    web)      need_vp; build_web ;;
    all)      need_docker; need_vp; build_firmware; build_web ;;
    *)        usage ;;
  esac
}

cmd_install() {
  local host=$1
  [ -f "$OUT/$FW" ] || die "out/$FW missing: ./run.sh build firmware"
  [ -f "$OUT/web/index.html" ] || die "out/web missing: ./run.sh build web"
  ssh "$host" mkdir -p "$DEST"
  # only what the Pi runs; the history in $DEST/data is left alone
  rsync -a --delete --exclude __pycache__ --exclude 'test_*.py' \
    "$ROOT/csi_motion" "$ROOT/devices" "$ROOT/out" "$host:$DEST/"
  echo "installed: $host:$DEST"
}

open_url() {
  if command -v open >/dev/null; then open "$1"
  elif command -v xdg-open >/dev/null; then xdg-open "$1" >/dev/null 2>&1
  fi
}

# pass the session's output through as it comes (a sudo password prompt has
# no newline) and open the browser once the dashboard is listening
follow() {
  local c line="" opened=""
  while IFS= read -r -n 1 -d '' c || [ -n "$c" ]; do
    printf '%s' "$c"
    if [ "$c" = $'\n' ]; then
      case $line in
        *"dashboard: http"*)
          if [ -z "$opened" ]; then
            opened=1
            printf 'dashboard: http://127.0.0.1:%s/ (Ctrl-C turns CSI off)\r\n' "$PORT"
            open_url "http://127.0.0.1:$PORT/"
          fi ;;
      esac
      line=""
    else
      line="$line$c"
    fi
  done
}

cmd_run() {
  local host=$1; shift
  [ -f "$OUT/$FW" ] || cmd_build firmware
  [ -f "$OUT/web/index.html" ] || cmd_build web
  if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then
    die "port $PORT is in use on this computer: PORT=8551 ./run.sh $host"
  fi
  cmd_install "$host"
  local args=""
  if [ $# -gt 0 ]; then args=$(printf ' %q' "$@"); fi
  # csi.py run turns CSI off however the session ends, on the Pi itself
  ssh -tt -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
    -L "$PORT:127.0.0.1:8550" "$host" "sudo $DEST/devices/rpi4/csi.py run$args" | follow
}

case ${1:-} in
  ""|-h|--help) usage ;;
  build)   shift; cmd_build "$@" ;;
  install) [ $# -eq 2 ] || usage; cmd_install "$2" ;;
  *)       cmd_run "$@" ;;
esac
