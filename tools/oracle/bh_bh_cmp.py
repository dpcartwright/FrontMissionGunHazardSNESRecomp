#!/usr/bin/env python3
"""Compare two dump116-format record files (e.g. v087ref against BizHawk 1.11.6) frame by frame.

    bh_bh_cmp.py A.bin B.bin [--len 8192] [--mask-stacks] [--show 5] [--off D] [--from F] [--to T]

Prints the number of common frames, how many are identical, and the first differing frames with
their differing addresses. --mask-stacks ignores $15E0-$16FF and $1D00-$1FFF. --off D compares A's
frame f with B's frame f + D (gh-verify GH_DUMP_REC files are this format too). --runs prints the
spans of consecutive identical / differing samples.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from bh_cmp import bh_records

ap = argparse.ArgumentParser()
ap.add_argument("a"); ap.add_argument("b"); ap.add_argument("--len", type=int, default=8192)
ap.add_argument("--mask-stacks", action="store_true"); ap.add_argument("--show", type=int, default=5)
ap.add_argument("--off", type=int, default=0); ap.add_argument("--from", dest="lo", type=int, default=0)
ap.add_argument("--to", dest="hi", type=int, default=1 << 62); ap.add_argument("--runs", action="store_true")
ap.add_argument("--ignore", default="", help="comma list of hex addresses or LO-HI ranges to ignore")
ap.add_argument("--min-run", type=int, default=1, help="--runs: only print DIFF spans of at least N samples")
a = ap.parse_args()
fa, la, ra = bh_records(a.a, a.len); fb, lb, rb = bh_records(a.b, a.len)
ib = {int(f): i for i, f in enumerate(fb)}
mask = np.ones(a.len, bool)
if a.mask_stacks:
    mask[0x15E0:0x1700] = False; mask[0x1D00:0x2000] = False
for tok in filter(None, a.ignore.split(",")):
    lo, _, hi = tok.partition("-")
    mask[int(lo, 16):int(hi or lo, 16) + 1] = False
n = same = 0; shown = 0; runs = []
for i, f in enumerate(fa):
    if not a.lo <= f <= a.hi: continue
    j = ib.get(int(f) + a.off)
    if j is None: continue
    n += 1
    d = np.nonzero((ra[i] != rb[j]) & mask)[0]
    ok = len(d) == 0
    if runs and runs[-1][0] == ok: runs[-1][2] = int(f)
    else: runs.append([ok, int(f), int(f)])
    if ok: same += 1
    elif shown < a.show:
        shown += 1
        print(f"frame {f}: {len(d)} differ: " + " ".join(f"{x:04X}" for x in d[:12]))
if a.runs:
    k = 0
    for idx, (ok, lo, hi) in enumerate(runs):
        if ok or (hi - lo) // 4 + 1 < a.min_run: continue
        print(f"  DIFF {lo}-{hi} (same before from {runs[idx-1][1] if idx else '-'})"); k += 1
        if k >= 40: break
print(f"common {n}, identical {same}" + (f", last frame {int(fa[-1])}" if len(fa) else ""))
