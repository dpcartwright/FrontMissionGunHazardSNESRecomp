#!/usr/bin/env bash
# Regenerate both editions from the current cfgs and gate them (from the repo root), unattended.
#
#   tools/oracle/gate_both.sh [jp|agtp|both]     (default both)
#
# JP: regenerate (old gen kept in ${RECOMP_WORK:-.work}/gen-jp-backup), rebuild web/build-native-jp; gates
#     tas-orig / tas-rs3 / tas-rs4 with their known hashes and the 14 JP difftests.
# AGTP: carry every JP profile over (tools/xlate_profile.py -> h/from-jp.json, identity from the
#     AGTP live profile), regenerate, rebuild web/build-native; gates: owner and e2e chains, the 14
#     AGTP difftests.
# A failed edition is restored (gen, from-jp.json, binary) and the script exits 2 (JP) or 3 (AGTP).
# Deployment (tools/build-web.sh, tools/build-windows.sh ) is left to the caller.
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1
what=${1:-both}

difftests() {  # SUFFIX ROM OUTDIR -> prints the number of passing runs (logs to stderr)
  mkdir -p "$3"
  for p in 4000 12000 20000 28000 36000 44000 51000; do for seed in 1 2; do
    echo "tools/difftest.sh web/build-seed$1/gh-verify web/build-native$1/gh-verify $2 sess/tas-rs $3 $p $((p/1000*10+seed)) $((p+15000))"
  done; done | xargs -P 5 -I{} bash -c '{} 2>&1 | tail -1' | tee -a /dev/stderr | grep -c " 0 mismatched"
}
regen() {  # GEN_DIR BACKUP REGEN_ARGS...
  local gen=$1 bak=$2; shift 2
  rm -rf "$bak"; cp -a "$gen" "$bak"
  (cd port && tools/regen.sh "$@" 2>&1 | grep -E "analysis: [0-9]+ (roots|AOT)|published|rror")
}

if [ "$what" != agtp ]; then
  regen port/src/gen-jp ${RECOMP_WORK:-.work}/gen-jp-backup --cfg-dir recomp-jp --rom ../vanilla/gh-j.sfc
  cmake --build web/build-native-jp --target gh-verify -j6 2>&1 | grep -E "error:" | head
  ok=1
  for sh in "tas-orig 4274ab180628ad5b" "tas-rs3 9135845f17704108" "tas-rs4 580917b8827c46a2"; do
    set -- $sh
    line=$(web/build-native-jp/gh-verify vanilla/gh-j.sfc sess/$1 2>&1 | tail -1)
    echo "$1: $line"
    case "$line" in *" 0 mismatched"*"hash $2"*) ;; *) ok=0 ;; esac
  done
  if [ $ok = 1 ]; then
    n=$(difftests -jp vanilla/gh-j.sfc dt/jp); echo "JP difftests passing: $n/14"; [ "$n" = 14 ] || ok=0
  fi
  if [ $ok = 0 ]; then
    echo "JP GATE FAILED: restoring"
    rm -rf port/src/gen-jp; cp -a ${RECOMP_WORK:-.work}/gen-jp-backup port/src/gen-jp
    cmake --build web/build-native-jp --target gh-verify -j6 >/dev/null 2>&1
    exit 2
  fi
  echo "JP OK"
fi

if [ "$what" != jp ]; then
  live=$(sed -n 's/^profiles = \["\(coverage\/[^"]*\)".*/\1/p' port/recomp/generate.toml)
  cp port/recomp/coverage/h/from-jp.json ${RECOMP_WORK:-.work}/from-jp.json.bak
  python3 tools/xlate_profile.py vanilla/gh-j.sfc vanilla/gh-agtp.sfc "port/recomp/$live" \
    port/recomp/coverage/h/from-jp.json port/recomp-jp/coverage/*.json port/recomp-jp/coverage/h/*.json
  regen port/src/gen ${RECOMP_WORK:-.work}/gen-agtp-backup --rom ../vanilla/gh-agtp.sfc
  cmake --build web/build-native --target gh-verify -j6 2>&1 | grep -E "error:" | head
  ok=1
  for sh in "owner 15" "e2e2 25"; do
    set -- $sh
    line=$(web/build-native/gh-verify vanilla/gh-agtp.sfc sess/$1/* 2>&1 | tail -1)
    echo "$1: $line"
    case "$line" in "$2 checkpoints compared, 0 mismatched"*) ;; *) ok=0 ;; esac
  done
  if [ $ok = 1 ]; then
    n=$(difftests "" vanilla/gh-agtp.sfc dt/agtp); echo "AGTP difftests passing: $n/14"; [ "$n" = 14 ] || ok=0
  fi
  if [ $ok = 0 ]; then
    echo "AGTP GATE FAILED: restoring"
    rm -rf port/src/gen; cp -a ${RECOMP_WORK:-.work}/gen-agtp-backup port/src/gen
    cp ${RECOMP_WORK:-.work}/from-jp.json.bak port/recomp/coverage/h/from-jp.json
    cmake --build web/build-native --target gh-verify -j6 >/dev/null 2>&1
    exit 3
  fi
  echo "AGTP OK"
fi
