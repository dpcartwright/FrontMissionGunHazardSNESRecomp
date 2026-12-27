#!/usr/bin/env bash
# Full-length differential gate (from the repo root): the whole corrected movie (sess/tas-full-op,
# 455,317 frames, allow_opposing) replayed by the interpreter-only build writes the checks, and the
# compiled build must reproduce them. Past 72,811 the port is off the movie's course, but it still
# plays (and runs far more code than the gates that stop near 72,700), so compiled and interpreted
# runs must agree to the end.
#
#   tools/oracle/fullgate.sh [jp|agtp]      (default jp; agtp replays the same input on the AGTP image)
#
# The checks are written once per edition and interpreter build (sess/tas-full-ck[-agtp]); delete the
# directory to rewrite them after a runtime change.
set -euo pipefail
cd "$(dirname "$0")/../.." || exit 1
ed=${1:-jp}
sfx=$([ "$ed" = jp ] && echo -jp || true)
rom=vanilla/$([ "$ed" = jp ] && echo gh-j || echo gh-agtp).sfc
d=sess/tas-full-ck$([ "$ed" = jp ] || echo -agtp)
if [ ! -s "$d/checks.txt" ]; then
  mkdir -p "$d"
  cp sess/tas-full-op/inputs.bin sess/tas-full-op/meta.json "$d/"
  : > "$d/checks.txt"
  GH_WRITE_CHECKS="$d/checks.tmp" web/build-seed$sfx/gh-verify "$rom" "$d" 2>&1 | tail -1
  mv "$d/checks.tmp" "$d/checks.txt"
fi
web/build-native$sfx/gh-verify "$rom" "$d" 2>&1 | tail -1
