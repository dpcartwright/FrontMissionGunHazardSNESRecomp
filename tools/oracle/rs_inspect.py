#!/usr/bin/env python3
"""Inspect a resync window: tools/oracle/rs_inspect.py WORKDIR K0 K1 STEP OUT.png [TAG]
Pairs (encode above, ours below, half size) for movie frames K0..K1 of the last window run
(WORKDIR/TAG/cap, TAG = w or t), plus the per-frame classification."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from PIL import Image
import resync as r

work, k0, k1, step, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
tag = sys.argv[6] if len(sys.argv) > 6 else "w"
st = json.load(open(os.path.join(work, "state.json")))
A, cap = st["anchor"], os.path.join(work, tag, "cap")
Ks = list(range(k0, k1 + 1, step))
W = Image.new("RGB", (min(len(Ks), 12) * 130, ((len(Ks) + 11) // 12) * 170))
for i, K in enumerate(Ks):
    x, y = (i % 12) * 130, (i // 12) * 170
    W.paste(Image.fromarray(np.asarray(r.ref[r.vframe(K, st["edits"])])), (x, y))
    W.paste(Image.fromarray(r.ours(cap, K - A).astype(np.uint8)), (x, y + 85))
W.save(out)
rows = r.classify(cap, A, k1 - A, st["edits"])
print(" ".join("%d:%.0f/%+d/%.0f/%.0f" % row for row in rows if row[0] >= k0 and (row[0] - k0) % step == 0))
