#!/usr/bin/env bash
# Build the browser module and the native verifier, and run the parity gates.
#
#   tools/build-web.sh            from the repo root (emsdk 4.0.6; EMSDK defaults to ~/emsdk)
#   GH_EDITION=jp tools/build-web.sh   the JP development edition (build dirs *-jp, ROM gh-j.sfc)
#
# Needs port/src/gen (port/tools/regen.sh) and vanilla/gh-agtp.sfc.
# Output: web/build-wasm$SFX/sim.{js,wasm} (copy to the play server's web/dist) and
# web/build-native$SFX/gh-verify. Gates, both must print OK:
#   parity  — native and wasm checkpoint hashes identical over 3000 frames
#   resume  — a wasm snapshot resumes exactly as the uninterrupted run
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
EMSDK="${EMSDK:-$HOME/emsdk}"
export PATH="$EMSDK:$EMSDK/upstream/emscripten:$(ls -d "$EMSDK"/node/*/bin | head -1):$PATH"
ED="${GH_EDITION:-agtp}"
SFX=""; [ "$ED" = agtp ] || SFX="-$ED"
if [ "$ED" = jp ]; then ROM="${ROM:-vanilla/gh-j.sfc}"; else ROM="${ROM:-vanilla/gh-agtp.sfc}"; fi
SYSROOT="$EMSDK/upstream/emscripten/cache/sysroot"

# recomp-persistence-core wants zlib; the wasm build takes emscripten's port.
[ -f "$SYSROOT/lib/wasm32-emscripten/libz.a" ] || embuilder build zlib >/dev/null

cmake -S web -B web/build-native$SFX -DCMAKE_BUILD_TYPE=Release -DGH_EDITION=$ED >/dev/null
cmake --build web/build-native$SFX -j"$(nproc)" >/dev/null
emcmake cmake -S web -B web/build-wasm$SFX -DCMAKE_BUILD_TYPE=Release -DGH_EDITION=$ED \
  -DZLIB_LIBRARY="$SYSROOT/lib/wasm32-emscripten/libz.a" -DZLIB_INCLUDE_DIR="$SYSROOT/include" >/dev/null
cmake --build web/build-wasm$SFX -j"$(nproc)" >/dev/null

node web/tools/parity.mjs web/build-wasm$SFX/sim.js "$ROM" 3000 >/tmp/gh-wasm$SFX.txt
web/build-native$SFX/gh-verify "$ROM" --trace 3000 >/tmp/gh-native$SFX.txt
if diff -q /tmp/gh-wasm$SFX.txt /tmp/gh-native$SFX.txt >/dev/null; then
  echo "parity OK ($(wc -l </tmp/gh-native$SFX.txt) checkpoints)"
else
  echo "parity FAILED"; diff /tmp/gh-wasm$SFX.txt /tmp/gh-native$SFX.txt | head; exit 2
fi
node web/tools/resume-check.mjs web/build-wasm$SFX/sim.js "$ROM" 2>/dev/null | tail -1
ls -la web/build-wasm$SFX/sim.js web/build-wasm$SFX/sim.wasm
