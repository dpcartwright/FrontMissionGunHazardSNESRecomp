#!/bin/bash
# Run gh-verify on sess/tas-orig to 14,180 under each SNESRECOMP_* setting given (one per argument,
# "base" = none) and score it with knob_probe.py against the 1.11.6 per-frame reference.
cd "$(dirname "$0")/../.." || exit 1
REF=${RECOMP_WORK:-.work}/ref116/low8k-every1-14000-14400.bin
for spec in "$@"; do
  d=${RECOMP_WORK:-.work}/knob/$(echo "$spec" | tr '=, ' '___'); rm -rf "$d"; mkdir -p "$d"
  env $( [ "$spec" = base ] || echo "$spec" | tr ',' ' ') GH_DUMP_EVERY=1 GH_DUMP_FROM=14090 GH_STOP_FRAME=14180 \
    GH_DUMP_PATH=$d/d web/build-native-jp/gh-verify vanilla/gh-j.sfc sess/tas-orig >/dev/null 2>&1
  printf '%-40s ' "$spec"; python3 tools/oracle/knob_probe.py $REF $d 14090 14180
done
