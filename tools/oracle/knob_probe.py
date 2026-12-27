#!/usr/bin/env python3
"""Score one port run (per-frame dumps) against the BizHawk reference around a timing slip.

    knob_probe.py BH_BIN OURS_DIR FROM TO

Prints the first frame whose low WRAM differs outside the task stacks ($15E0-$16FF, $1D00-$1FFF),
the loop-progress lead (difference of the word at saved-S+12, the 14,1xx copy loop's remaining
count) at a few frames, and the frame where $0044 first leaves $4040.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from bh_cmp import bh_records, Ours

bh, od, a, b = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
fr, lg, rows = bh_records(bh, 8192)
o = Ours(od, 8192, 1)
mask = np.ones(8192, bool); mask[0x15E0:0x1700] = False; mask[0x1D00:0x2000] = False
w = lambda r, x: int(r[x]) | int(r[x + 1]) << 8
first = None; sw = {"ref": None, "ours": None}; leads = []
for i, f in enumerate(fr):
    if not a <= f <= b: continue
    r, q = rows[i], o.get(int(f))
    if q is None: continue
    q = np.asarray(q[:8192])
    if first is None and np.any((r != q) & mask): first = int(f)
    for k, m in (("ref", r), ("ours", q)):
        if sw[k] is None and w(m, 0x44) != 0x4040 and f > 14100: sw[k] = int(f)
    if f in (14120, 14140, 14160, 14166):
        leads.append(f"{f}:{w(q, w(q, 0x15BE) + 12) - w(r, w(r, 0x15BE) + 12):+d}")
print(f"first_nonstack_diff={first} switch ref={sw['ref']} ours={sw['ours']} lead {' '.join(leads)}")
