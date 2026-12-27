#!/usr/bin/env bash
# Fetch the pinned framework into external/ (git-ignored), from external.pins.
# Usage: tools/fetch-sources.sh [name...]   (default: snesrecomp)
# Pins are full commit SHAs; a checkout already at the pin is left alone.
# patches/<name>/*.patch are then applied in order, once (the applied series is recorded);
# they are runtime fixes on top of the pinned framework branch.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
names=("$@"); [ ${#names[@]} -gt 0 ] || names=(snesrecomp)
for n in "${names[@]}"; do
  spec=$(sed -n "s/^${n} = //p" external.pins)
  [ -n "$spec" ] || { echo "no pin for $n" >&2; exit 1; }
  url=${spec%#*}; ref=${spec#*#}
  dir=external/$n
  if [ -d "$dir/.git" ] && [ "$(git -C "$dir" rev-parse HEAD)" = "$ref" ]; then
    echo "$n: at $ref"; continue
  fi
  [ -d "$dir/.git" ] || git clone -q --filter=blob:none "$url" "$dir"
  git -C "$dir" fetch -q origin "$ref" 2>/dev/null || git -C "$dir" fetch -q origin
  git -C "$dir" -c advice.detachedHead=false checkout -q "$ref"
  rm -f "$(git -C "$dir" rev-parse --absolute-git-dir)/applied-patches"
  git -C "$dir" submodule update -q --init --recursive
  echo "$n: checked out $(git -C "$dir" rev-parse HEAD)"
done
# The series is applied once and recorded (a hash of all patch files) in the checkout's git dir:
# later patches touch lines earlier ones changed, so a per-patch "already applied" probe is not
# reliable on a re-run.
for n in "${names[@]}"; do
  patches=()
  for p in "$ROOT"/patches/"$n"/*.patch; do if [ -f "$p" ]; then patches+=("$p"); fi; done
  [ ${#patches[@]} -gt 0 ] || continue
  dir=external/$n
  stamp=$(cat "${patches[@]}" | git hash-object --stdin)
  mark="$(git -C "$dir" rev-parse --absolute-git-dir)/applied-patches"
  if [ -f "$mark" ] && [ "$(cat "$mark")" = "$stamp" ]; then
    echo "$n: ${#patches[@]} patch(es) already applied"; continue
  fi
  if ! git -C "$dir" diff --quiet HEAD; then
    echo "$n: $dir has local changes and no record of this patch series." >&2
    echo "  Discard them (git -C $dir checkout -- . && git -C $dir clean -fd) and re-run." >&2
    exit 1
  fi
  for p in "${patches[@]}"; do
    git -C "$dir" apply "$p" || {
      echo "$n: $(basename "$p") does not apply at the pinned commit; stopping" >&2
      exit 1
    }
    echo "$n: applied $(basename "$p")"
  done
  echo "$stamp" > "$mark"
done
