#!/usr/bin/env python3
"""Sequence of interpreted dispatches through one RTS, from a SNESRECOMP_INTERP_CTRACE log.

  SNESRECOMP_INTERP_CTRACE=F0:F1 gh-verify ROM SESSION 2>&1 >/dev/null | dispatch_seq.py RTS_PC24 [ENTRY_PC24]

Prints "frame target" for every instruction executed right after RTS_PC24 (the dispatch target),
and "frame entry S?" lines for ENTRY_PC24. ctrace logs a replayed instruction twice (same pc and
cycle): duplicates are dropped. Addresses and frame numbers only.
"""
import re
import sys

rts = sys.argv[1].upper()
entry = sys.argv[2].upper() if len(sys.argv) > 2 else None
prev = None
last = None
for line in sys.stdin:
    m = re.search(r"\[ctrace\] f=(\d+) pc=([0-9A-F]{6}) op=[0-9A-F]{2} mc=(\d+)", line)
    if not m:
        continue
    f, pc, mc = m.group(1), m.group(2), m.group(3)
    if (pc, mc) == last:
        continue
    last = (pc, mc)
    if prev == rts:
        print(f, pc)
    if entry and pc == entry:
        print(f, "entry")
    prev = pc
