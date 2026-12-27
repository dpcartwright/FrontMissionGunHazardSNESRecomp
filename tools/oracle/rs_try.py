#!/usr/bin/env python3
"""Trial run for a resync workdir:
  tools/oracle/rs_try.py WORKDIR ANCHOR FRAMES OUT.png K0 K1 STEP [--drop-edit AT] [--edit AT:SHIFT ...]
Runs movie frames ANCHOR+1..ANCHOR+FRAMES from WORKDIR/states/ANCHOR.state with WORKDIR's script,
optionally undoing recorded edits at or after ANCHOR (--drop-edit) and applying trial edits, then
prints the first desync and renders encode/ours pairs for K0..K1 (tag 'x', so the driver's
w/t captures are left alone)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from PIL import Image
import resync as r

a = sys.argv[1:]
work, A, n, out, k0, k1, step = a[0], int(a[1]), int(a[2]), a[3], int(a[4]), int(a[5]), int(a[6])
st = json.load(open(os.path.join(work, "state.json")))
pads = r.parse_script(os.path.join(work, "script.txt"))
edits = list(st["edits"])
for i, x in enumerate(a):
    if x == "--drop-edit":
        at = int(a[i + 1])
        e = next(e for e in edits if e["at"] == at)
        pads = r.shift(pads, at, -e["shift"]) if e["shift"] < 0 else \
            np.concatenate([pads[:, :at], pads[:, at + e["shift"]:]], axis=1)
        edits.remove(e)
for i, x in enumerate(a):
    if x == "--edit":
        at, d = map(int, a[i + 1].split(":"))
        pads = r.shift(pads, at, d)
        edits.append({"at": at, "shift": d})
state = os.path.join(work, "states", f"{A}.state") if A else None
cap = r.run(work, A, state, pads, n, tag="x")
rows = r.classify(cap, A, n, edits)
print("first desync:", r.first_desync(rows), "|", r.summary(rows))
Ks = list(range(k0, k1 + 1, step))
W = Image.new("RGB", (min(len(Ks), 12) * 130, ((len(Ks) + 11) // 12) * 170))
for i, K in enumerate(Ks):
    x, y = (i % 12) * 130, (i // 12) * 170
    W.paste(Image.fromarray(np.asarray(r.ref[r.vframe(K, edits)])), (x, y))
    W.paste(Image.fromarray(r.ours(cap, K - A).astype(np.uint8)), (x, y + 85))
W.save(out)
print(" ".join("%d:%.0f/%+d/%.0f/%.0f" % row for row in rows if row[0] >= k0 and row[0] <= k1
               and (row[0] - k0) % step == 0))
