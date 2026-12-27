#!/usr/bin/env python3
"""Compare BizHawk reference WRAM (tools/oracle/bizhawk/dump.lua records) with port WRAM dumps.

    bh_cmp.py BH_WRAM_BIN OURS --len N [--offsets -3..3] [--ours-npy-every 4] [--report-every 500]

OURS is a directory of gh-verify GH_DUMP_PATH files (`d.<frame>`, WRAM first) or a .npy of WRAM rows
taken every --ours-npy-every frames (row i = frame (i + 1) * every, as GH_DUMP_EVERY writes them).
For every BizHawk record (frame f) it finds the offset d with the fewest differing bytes in the first
N bytes between BizHawk f and ours f + d, and prints per-frame best offset and diff count. Summary:
how many frames match exactly, and the first frame where no offset matches.
"""
import argparse
import glob
import os
import struct
import sys

import numpy as np


def bh_records(path, n_len):
    rec = 8 + n_len
    data = np.fromfile(path, dtype=np.uint8)
    k = len(data) // rec
    data = data[:k * rec].reshape(k, rec)
    frames = data[:, :4].copy().view("<u4").ravel()
    lags = data[:, 4:8].copy().view("<u4").ravel()
    return frames, lags, data[:, 8:]


class Ours:
    def __init__(self, src, n_len, every):
        self.n, self.every = n_len, every
        if src.endswith(".npy"):
            self.arr = np.load(src, mmap_mode="r")
            self.files = None
        else:
            self.arr = None
            self.files = {int(f.rsplit(".", 1)[1]): f for f in glob.glob(os.path.join(src, "d.*"))}

    def get(self, frame):
        if self.arr is not None:
            if frame % self.every:
                return None
            i = frame // self.every - 1
            return None if i < 0 or i >= len(self.arr) else np.asarray(self.arr[i, :self.n])
        f = self.files.get(frame)
        return None if f is None else np.frombuffer(open(f, "rb").read(self.n), dtype=np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bh")
    ap.add_argument("ours")
    ap.add_argument("--len", type=int, required=True, help="bytes per BizHawk record (dump_params LEN)")
    ap.add_argument("--cmp-len", type=int, default=0, help="compare only the first N bytes (default all)")
    ap.add_argument("--offsets", default="-3:3")
    ap.add_argument("--ours-npy-every", type=int, default=4)
    ap.add_argument("--report-every", type=int, default=0)
    ap.add_argument("--from-frame", type=int, default=0)
    ap.add_argument("--to-frame", type=int, default=1 << 30)
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.offsets.split(":"))
    n = a.cmp_len or a.len
    frames, lags, rows = bh_records(a.bh, a.len)
    ours = Ours(a.ours, n, a.ours_npy_every)
    exact, first_bad, last_d, compared = 0, None, None, 0
    for f, lag, row in zip(frames, lags, rows):
        if not a.from_frame <= f <= a.to_frame:
            continue
        best = None
        for d in range(lo, hi + 1):
            o = ours.get(int(f) + d)
            if o is None:
                continue
            nd = int(np.count_nonzero(o != row[:n]))
            if best is None or nd < best[1]:
                best = (d, nd)
        if best is None:
            continue
        compared += 1
        exact += best[1] == 0
        if best[1] and first_bad is None:
            first_bad = (int(f), best)
        if a.report_every and (f % a.report_every == 0 or best[0] != last_d):
            print(f"bh frame {f} lag {lag}: best offset {best[0]:+d}, {best[1]} bytes differ")
        last_d = best[0]
    print(f"compared {compared} frames, exact {exact}, first inexact {first_bad}")


if __name__ == "__main__":
    sys.exit(main())
