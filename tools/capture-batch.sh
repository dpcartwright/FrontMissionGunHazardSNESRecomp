#!/usr/bin/env bash
# Coverage capture with the compiled build (from the repo root): every session given is replayed with
# SNESRECOMP_TIER2_CAPTURE=1 by one gh-verify binary, the captures are stripped together
# (tools/strip_capture.py: discoveries only) into port/recomp[-jp]/coverage/NAME.json, and the
# replay summary of each is printed (a capture run must still match its checks).
#
#   tools/capture-batch.sh EDITION NAME SESSION...
#
# Captures of one binary only: regenerate after a whole batch, never mix binaries in one NAME.
set -euo pipefail
ed=$1 name=$2; shift 2
sfx=$([ "$ed" = jp ] && echo -jp || true)
rom=vanilla/$([ "$ed" = jp ] && echo gh-j || echo gh-agtp).sfc
bin=web/build-native$sfx/gh-verify
out=${RECOMP_WORK:-.work}/gh-cap/$ed-$name
rm -rf "$out"; mkdir -p "$out"
run() {
  local s=$1 tag; tag=$(basename "$s")
  SNESRECOMP_TIER2_CAPTURE=1 SNESRECOMP_TIER2_MANIFEST="$out/$tag.json" SNESRECOMP_TIER2_JOURNAL="$out/$tag.jsonl" \
    "$bin" "$rom" "$s" 2>/dev/null | tail -n 1 | sed "s|^|$tag: |"
}
export -f run; export out bin rom
for s in "$@"; do if [ -d "$s" ]; then echo "$s"; fi; done | xargs -P 5 -I{} bash -c 'run {}'
dest=port/recomp$sfx/coverage/$name.json
python3 tools/strip_capture.py "$out"/*.json "$out"/*.jsonl -o "$dest"
