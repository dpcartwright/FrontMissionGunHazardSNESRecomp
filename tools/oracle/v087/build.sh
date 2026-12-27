#!/bin/bash
# Build v087ref: BizHawk 1.11.6's libsnes (bsnes v087, profile compatibility, as the 3180M movie was
# recorded) from the 1.11.6 tag, linked to driver.cpp. GPL source fetched into SRC (default
# ${RECOMP_WORK:-.work}/src/bh), outside the repo. Untrusted code: build and run it in a sandbox (a VM or WSL instance).
#   build.sh [OUT_BIN]   (default ${RECOMP_WORK:-.work}/v087ref)
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
W=$(realpath -m "${RECOMP_WORK:-.work}")
SRC=$(realpath -m "${SRC:-$W/src/bh}")
OUT=$(realpath -m "${1:-$W/v087ref}")
if [ ! -d "$SRC/libsnes/bsnes" ]; then
  git clone -q --filter=blob:none --no-checkout --depth 1 --branch 1.11.6 https://github.com/TASVideos/BizHawk.git "$SRC"
  (cd "$SRC" && git sparse-checkout set libsnes && git checkout -q)
fi
test "$(git -C "$SRC" rev-parse HEAD)" = de576bb067730f7c9328b6fdb4473acf3a30d2ec
cd "$SRC/libsnes/bsnes"
# Linux build: no Windows IPC wrapper, no Windows.h.
sed -i 's/^objects := $(objects) libsnes libsnes_pwrap$/objects := $(objects) libsnes/' target-libsnes/Makefile
sed -i 's|^#include <Windows.h>|//#include <Windows.h>|' target-libsnes/libsnes.cpp
mkdir -p obj out
# 2012 nall opens namespaces over the standard headers; pre-include them for g++ 13.
INC="-include utility -include type_traits -include vector -include functional -include sstream -include string
 -include algorithm -include memory -include initializer_list -include new -include tuple -include cmath"
platform=x target=libsnes profile=compatibility compiler=gcc cpp="g++ -std=gnu++11 $(echo $INC)" \
  BIZWINCFLAGS="-I. -O2 -fPIC -DHOOKS -fpermissive -w -include stdint.h -include stddef.h -include string.h -include limits.h" \
  make -e -j8 out/libsnes.a 2>&1 | grep -E "error" || true
[ -f out/libsnes.a ] || { platform=x target=libsnes profile=compatibility compiler=gcc cpp="g++ -std=gnu++11 $(echo $INC)" \
  BIZWINCFLAGS="-I. -O2 -fPIC -DHOOKS -fpermissive -w -include stdint.h -include stddef.h -include string.h -include limits.h" \
  make -e -j8 2>&1 | grep -E "error" || true; }
test -f out/libsnes.a
# base/base.cpp holds cdlInfo (BizHawk's code-data logger); pwrap_init is the IPC wrapper's (stubbed).
g++ -O2 -std=gnu++11 -fpermissive -w -I. $(echo $INC) -include stdint.h -c base/base.cpp -o obj/base-linux.o
g++ -O2 -std=gnu++11 -I target-libsnes -o "$OUT" "$here/driver.cpp" obj/base-linux.o out/libsnes.a -ldl -lpthread
echo "built $OUT"
