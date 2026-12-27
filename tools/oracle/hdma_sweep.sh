#!/bin/bash
# The unmodified movie (with opposite directions) under SNESRECOMP_HDMA_V087 for each PHASE x SYNC,
# to frame TO; prints the first lasting divergence from the v087ref reference (bh_bh_cmp --runs).
#   hdma_sweep.sh TO "PHASES" "SYNCS"     (from the repo root; needs ${RECOMP_WORK:-.work}/sess-orig-op)
cd "$(dirname "$0")/../.." || exit 1
TO=${1:-60000}; REF=${RECOMP_WORK:-.work}/ref116/v087-full-every4.bin
for sy in ${3:-6 8}; do for ph in ${2:-0 1 2 3 4 5 6 7}; do
  ( SNESRECOMP_HDMA_V087=1 SNESRECOMP_HDMA_PHASE=$ph SNESRECOMP_HDMA_SYNC=$sy GH_DUMP_REC=${RECOMP_WORK:-.work}/hs-$ph-$sy.bin \
      GH_DUMP_REC_EVERY=4 GH_STOP_FRAME=$TO web/build-native-jp/gh-verify vanilla/gh-j.sfc ${RECOMP_WORK:-.work}/sess-orig-op >/dev/null 2>&1
    r=$(python3 tools/oracle/bh_bh_cmp.py $REF ${RECOMP_WORK:-.work}/hs-$ph-$sy.bin --mask-stacks --ignore 15BE-15BF,1C1E --runs --min-run 3 --show 0 --from 12 | grep DIFF | head -1)
    echo "phase $ph sync $sy: first lasting ${r:-none to $TO}"; rm -f ${RECOMP_WORK:-.work}/hs-$ph-$sy.bin ) &
  while [ "$(jobs -r | wc -l)" -ge 6 ]; do sleep 2; done
done; done; wait
