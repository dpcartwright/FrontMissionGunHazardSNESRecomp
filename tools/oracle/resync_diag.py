#!/usr/bin/env python3
"""What differs at a v087_resync stall: probe the state's timeline around its frontier.

    resync_diag.py STATE.json [SPAN=600] [OFFSET_DELTA=0]

Runs the port from the frontier snapshot to good_to + SPAN (at off + OFFSET_DELTA) and prints, per
reference sample with differences, the count and the first addresses, plus lag-flag mismatches. It
prints addresses and counts only.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v087_resync as R  # noqa: E402
from bh_cmp import bh_records  # noqa: E402

st = json.load(open(sys.argv[1]))
span = int(sys.argv[2]) if len(sys.argv) > 2 else 600
dd = int(sys.argv[3]) if len(sys.argv) > 3 else 0
R.HDMA = st.get("hdma_v087")
R.WORK = st.get("work", R.WORK)
words = R.load_words(st["inputs"])
off, good = st["off"] + dd, st["good_to"]
snap = f"{R.WORK}/snap-{max(good - 400, 0) + st['off']}.snap"
rec = R.run(words, st["poke_add"], st["allow_opposing"], snap, good + span + off, off % 4, "diag")
res = R.compare(rec, off, good - 400, good + span)
idx, _ = R.ref()
rf, rl, _ = bh_records(R.REF, R.LEN)
reflag = {int(f): int(l) for f, l in zip(rf, rl)}
pf, pl, _ = bh_records(rec, R.LEN)
ourlag = {int(f) - off: int(l) for f, l in zip(pf, pl)}
for r, d, _, _ in res:
    lag = "" if reflag.get(r) == ourlag.get(r) else f" lag ref={reflag.get(r)} ours={ourlag.get(r)}"
    if len(d) or lag:
        print(f"{r}: {len(d)} {' '.join('%04X' % x for x in d[:14])}{lag}")
if os.environ.get("DIAG_AT"):
    for at in map(int, os.environ["DIAG_AT"].split(",")):
        for r, d, a, b in res:
            if r == at:
                print(f"values at {r} (addr ref ours):", " ".join(f"{x:04X}:{a[x]:02X}/{b[x]:02X}" for x in d))
