#!/usr/bin/env bash
# Quick JP check after a profile change (from the repo root): regenerate JP, rebuild build-native-jp and
# replay the given difftest sessions against their existing checks (default the 14 under dt/jp).
#   tools/oracle/quick_dt.sh [dt/jp/syn-44000-442 ...]
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1
(cd port && tools/regen.sh --cfg-dir recomp-jp --rom ../vanilla/gh-j.sfc 2>&1 | grep -E "analysis: [0-9]+ (roots|AOT)|rror")
cmake --build web/build-native-jp --target gh-verify -j8 2>&1 | grep -E "error:" | head
[ $# -gt 0 ] || set -- $(ls -d dt/jp/syn-* | grep -v '\.')
for s in "$@"; do echo "$s: $(web/build-native-jp/gh-verify vanilla/gh-j.sfc "$s" 2>&1 | tail -1)"; done
