#!/usr/bin/env python3
"""Per-frame error of the last rs_try run: tools/oracle/rs_rows.py WORKDIR ANCHOR FRAMES STEP
prints K:err0/best-offset every STEP frames (capture in WORKDIR/x/cap)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import resync as r
work, A, n, step = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])
st = json.load(open(os.path.join(work, "state.json")))
rows = r.classify(os.path.join(work, "x", "cap"), A, n, st["edits"])
print(" ".join("%d:%.0f/%+d" % (k, e0, d) for k, e0, d, eb, m in rows if (k - A) % step == 0))
