#!/usr/bin/env python3
"""Per-frame view of the task-switch state, reference (BizHawk record file) against port dumps.

    stackdiff.py BH_BIN OURS_DIR FROM TO [--len 8192] [--off 0]

Prints, per frame, the words $15BC/$15BE (the two tasks' saved S), $0044/$0046, and the low-WRAM
addresses that differ at offset --off (ours frame = reference frame + off).
"""
import argparse, sys, os
sys.path.insert(0, os.path.dirname(__file__))
from bh_cmp import bh_records, Ours

ap = argparse.ArgumentParser()
ap.add_argument("bh"); ap.add_argument("ours"); ap.add_argument("a", type=int); ap.add_argument("b", type=int)
ap.add_argument("--len", type=int, default=8192); ap.add_argument("--off", type=int, default=0)
ap.add_argument("--maxaddr", type=int, default=12)
a = ap.parse_args()
fr, lg, rows = bh_records(a.bh, a.len)
ours = Ours(a.ours, a.len, 1)
w = lambda r, x: int(r[x]) | int(r[x + 1]) << 8
for i, f in enumerate(fr):
    if not (a.a <= f <= a.b):
        continue
    o = ours.get(int(f) + a.off)
    if o is None:
        continue
    r = rows[i]
    d = [x for x in range(a.len) if r[x] != o[x]]
    print(f"{f} lag={lg[i]} ref 15BC={w(r,0x15BC):04X} 15BE={w(r,0x15BE):04X} 44={w(r,0x44):04X} 46={w(r,0x46):04X} | "
          f"ours 15BC={w(o,0x15BC):04X} 15BE={w(o,0x15BE):04X} 44={w(o,0x44):04X} 46={w(o,0x46):04X} | "
          f"{len(d)}: " + " ".join(f"{x:04X}" for x in d[:a.maxaddr]))
