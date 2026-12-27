#!/usr/bin/env bash
# Headless run of the desktop build with its own config + save RAM (from the repo root).
#
#   tools/run-headless.sh jp|agtp OUTDIR [host args...]
#
# The host anchors config.ini and saves/save.srm to the directory of --config (default: the
# executable's), so two runs of one build otherwise share save RAM: a run started while another
# had saved sees "Continue" and plays a different game (2026-12-23). OUTDIR gets config.ini,
# saves/ (empty = power-on with clean SRAM, as a movie from power-on expects) and run.log.
# Relative paths in host args are resolved against OUTDIR.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ed=${1:?edition jp|agtp}; out=${2:?outdir}; shift 2
case "$ed" in
  jp) exe="$ROOT/port/build-jp/FrontMissionGunHazardSNESRecomp"; rom="$ROOT/vanilla/gh-j.sfc" ;;
  agtp) exe="$ROOT/port/build/FrontMissionGunHazardSNESRecomp"; rom="$ROOT/vanilla/gh-agtp.sfc" ;;
  *) echo "edition must be jp or agtp" >&2; exit 2 ;;
esac
mkdir -p "$out"
out="$(cd "$out" && pwd)"
rm -rf "$out/saves"
cp "$(dirname "$exe")/config.ini" "$out/config.ini"
cd "$out"
exec env -u DISPLAY -u WAYLAND_DISPLAY SDL_VIDEO_DRIVER=offscreen "$exe" --no-launcher --config "$out/config.ini" \
  --rom "$rom" "$@" > "$out/run.log" 2>&1
