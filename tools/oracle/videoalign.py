#!/usr/bin/env python3
"""Align recomp captures with the TASVideos encode of 3180M (the only reference that follows the movie).

  videoalign.py VIDEO.rgb FIRST_N CAPDIR [--window W] [--step S] [--from K] [--to K]

VIDEO.rgb: raw rgb24 256x224 frames decoded from the encode, starting at encode frame FIRST_N
(ffmpeg -i tas3180m.mkv -f rawvideo -pix_fmt rgb24 ...). CAPDIR: frame_KKKKKK.png captures of a run
on the movie's input (K = movie frame, 1-based).

Geometry (measured 2026-12-23 on movie frames 1210-1290): encode frame n = K - 1 + 120 (120-frame
TASVideos lead-in); the encode shows our lines 16..207 stretched to 224 (y_video = 1.17*y - 19), same
width. Colour differences are small after the warp (mean abs error ~7 on matching frames vs ~25 on
neighbours in motion).

For each capture K it prints the encode offset (n - (K-1+120)) with the lowest error within
±window, and the error. Offset 0 = in step with the movie; a negative offset = our run is behind.
"""
import glob
import re
import sys

import numpy as np
from PIL import Image

SY, OY = 1.17, -19


def warp(r):
    vy = np.arange(224)
    y = np.clip(((vy - OY) / SY).round().astype(int), 0, 223)
    return r[y]


def main():
    a = sys.argv[1:]
    if len(a) < 3:
        sys.exit(__doc__)
    path, first, capdir = a[0], int(a[1]), a[2]
    opt = lambda k, d: int(a[a.index(k) + 1]) if k in a else d
    win, step, k0, k1 = opt("--window", 60), opt("--step", 1), opt("--from", 0), opt("--to", 1 << 30)
    v = np.memmap(path, dtype=np.uint8, mode="r").reshape(-1, 224, 256, 3)
    caps = {}
    for f in glob.glob(capdir + "/frame_*.png"):
        k = int(re.search(r"frame_(\d+)", f).group(1))
        if k0 <= k <= k1:
            caps[k] = f
    for k in sorted(caps)[::step]:
        r = warp(np.asarray(Image.open(caps[k]).convert("RGB"), dtype=np.int16))[40:200]
        c = k - 1 + 120 - first
        errs = [(np.abs(v[n, 40:200].astype(np.int16) - r).mean(), n - c)
                for n in range(max(0, c - win), min(len(v), c + win + 1))]
        if not errs:
            continue
        e0 = next((e for e, d in errs if d == 0), float("nan"))
        e, d = min(errs)
        print(f"K={k} best={d:+d} err={e:.1f} err@0={e0:.1f}")


if __name__ == "__main__":
    main()
