#!/bin/bash
# Build what the Pi needs into out/. Run it on a host with Docker (Mac, x86
# Linux), not on the Pi.
#
#   ./build.sh            firmware and dashboard
#   ./build.sh firmware   nexmon_csi firmware  -> out/brcmfmac43455-sdio.bin
#   ./build.sh web        dashboard            -> out/web
#
# The firmware is built from upstream nexmon and nexmon_csi at fixed commits.
# Only the parts the build reads are fetched, into .cache/. The patched
# firmware may not be redistributed, so everyone builds their own (README.md).
set -euo pipefail

ROOT=$(cd "$(dirname "$0")" && pwd)
OUT=$ROOT/out
CACHE=$ROOT/.cache
FW=brcmfmac43455-sdio.bin

NEXMON_URL=https://github.com/seemoo-lab/nexmon.git
NEXMON_REV=fe7c7481dc15dac1e4fee69576e961982cb0064b
CSI_URL=https://github.com/seemoo-lab/nexmon_csi.git
CSI_REV=1232edf2cf1e7ae0561676c49e4dd4eb22c8a27e
# what the bcm43455c0 7.45.189 build reads from nexmon (about 450 MB of 2 GB)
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

die() { echo "build: $*" >&2; exit 1; }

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

cmd_firmware() {
  command -v docker >/dev/null || die "docker not found"
  echo "fetching nexmon ${NEXMON_REV:0:8} and nexmon_csi ${CSI_REV:0:7} into .cache/"
  fetch "$CACHE/nexmon" "$NEXMON_URL" "$NEXMON_REV" "${NEXMON_DIRS[@]}"
  fetch "$CACHE/nexmon_csi" "$CSI_URL" "$CSI_REV"
  work=$(mktemp -d "${TMPDIR:-/tmp}/nexmon-build.XXXXXX")
  trap 'rm -rf "$work"' EXIT
  # the build writes into the tree: use a scratch copy with nexmon_csi at the
  # path nexmon expects
  rsync -a --exclude .git "$CACHE/nexmon/" "$work/"
  mkdir -p "$work/patches/bcm43455c0/7_45_189"
  rsync -a --exclude .git "$CACHE/nexmon_csi/" "$work/patches/bcm43455c0/7_45_189/nexmon_csi/"
  docker build --platform linux/386 -t nexmon-build-i386 "$ROOT/firmware"
  docker run --rm --platform linux/386 -v "$work:/work/nexmon" \
    -v "$ROOT/firmware:/tools:ro" -e GIT_VERSION="${CSI_REV:0:7}" \
    nexmon-build-i386 bash /tools/build-fw.sh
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
    die "Vite+ (vp) or pnpm not found: install Vite+ (https://viteplus.dev)"
  fi
  echo "dashboard: $OUT/web"
}

case ${1:-all} in
  firmware) cmd_firmware ;;
  web)      cmd_web ;;
  all)      cmd_firmware; cmd_web ;;
  *) sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
