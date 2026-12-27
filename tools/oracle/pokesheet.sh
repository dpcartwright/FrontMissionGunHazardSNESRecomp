#!/bin/bash
# Contact sheet of the JP TAS session with pokes (from the repo root):
#   tools/oracle/pokesheet.sh TAG POKESPEC FROM TO STEP [SESSION]
# POKESPEC is gh-verify's GH_POKE (FROM-TO:ADDR:VALUE,...; empty = none). Sheet: ${RECOMP_WORK:-.work}/gh-pk/TAG.png
set -eu
cd "$(dirname "$0")/../.."
PK=${RECOMP_WORK:-.work}/gh-pk
t=$1; mkdir -p "$PK/$t"; rm -f "$PK/$t"/*
GH_POKE="$2" GH_SHOT_EVERY=$5 GH_SHOT_FROM=$3 GH_STOP_FRAME=$4 GH_SHOT_PATH=$PK/$t/s \
  web/build-native-jp/gh-verify vanilla/gh-j.sfc "${6:-sess/tas-rs}" >/dev/null 2>&1 || true
python3 - "$t" "$PK" <<'PY'
import sys, glob
from PIL import Image
t, pk = sys.argv[1], sys.argv[2]; fs = sorted(glob.glob(f'{pk}/{t}/s.*.ppm'))
W = Image.new('RGB', (10 * 128, ((len(fs) + 9) // 10) * 112))
for i, f in enumerate(fs):
    W.paste(Image.open(f).resize((128, 112)), ((i % 10) * 128, (i // 10) * 112))
W.save(f'{pk}/{t}.png'); print(t, len(fs))
PY
