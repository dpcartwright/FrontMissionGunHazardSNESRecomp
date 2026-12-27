#!/usr/bin/env bash
# Decode the TASVideos encode of 3180M into the reference tools/resync.py compares against.
#
#   tools/oracle/decode-ref.sh [OUTDIR=${RECOMP_WORK:-.work}/gh-ref]     (needs ffmpeg, python3-numpy)
#
# Source: https://archive.org/download/frontmissiongunhazard-tas-hetfield90/frontmissiongunhazard-tas-hetfield90.mkv
# (sha256 b3083b296955a2e79a70dd41c1dd9ee53de01692416251fac9f148a7f89ba5ca, 411,456,788 bytes; copy at
# OUTDIR/tas3180m.mkv). The encode is variable frame rate: repeated frames are merged, timestamps are
# milliseconds. A constant-rate decode (ffmpeg's fps filter) puts frames a few positions apart between
# ffmpeg versions (5 frames between 6.1 and 9.0, measured 2026-12-23), so the frames are kept as
# stored and mapped to frame indices here: the rate that keeps every timestamp's fractional frame
# constant is 60.098474 fps (circular fit, resultant 0.994), every stored frame then lands within
# 0.035 of an index and no two share one.
#
# Output: vfr128x80.rgb (stored frames, encode rows 40..199 at half size, rgb24) and vfr-index.npy
# (encode frame index -> stored frame). Encode frame n = movie frame K - 1 + 120.
set -euo pipefail
OUT=${1:-${RECOMP_WORK:-.work}/gh-ref}
cd "$OUT"
ffprobe -v error -select_streams v:0 -show_entries packet=pts -of csv=p=0 tas3180m.mkv | sort -n > pts.txt
ffmpeg -v error -y -i tas3180m.mkv -map 0:v:0 -vf "crop=256:160:0:40,scale=128:80:flags=area" \
  -fps_mode passthrough -f rawvideo -pix_fmt rgb24 vfr128x80.rgb
python3 - <<'EOF'
import numpy as np
p = np.loadtxt("pts.txt", dtype=np.float64) / 1000
base = 21477272.727 / 357366
best = max(((abs(np.exp(2j * np.pi * p * base * (1 + ppm * 1e-6)).mean()), base * (1 + ppm * 1e-6))
            for ppm in np.arange(-50, 50, 0.05)))
f = best[1]
x = p * f
n = np.rint(x - (x - np.rint(x)).mean()).astype(np.int64)
assert (np.diff(n) > 0).all(), "two stored frames on one index"
idx = np.full(n[-1] + 1, -1, dtype=np.int64)
idx[n] = np.arange(len(n))
idx = np.maximum.accumulate(idx).astype(np.int32)
np.save("vfr-index.npy", idx)
print(f"rate {f:.6f} fps, {len(n)} stored frames, {len(idx)} frame indices")
EOF
