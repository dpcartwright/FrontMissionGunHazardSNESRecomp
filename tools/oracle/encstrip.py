#!/usr/bin/env python3
"""Full-size encode frames for movie frames K (with WORKDIR's edits), 4 per row:
  tools/oracle/encstrip.py WORKDIR OUT.png K...
Decodes the encode from the start (it does not seek cleanly) and picks stored frames by number."""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from PIL import Image
import resync as r

work, out, Ks = sys.argv[1], sys.argv[2], [int(k) for k in sys.argv[3:]]
st = json.load(open(os.path.join(work, "state.json")))
refdir = os.path.dirname(r.REF)
ss = [int(r._index[r.vframe(K, st["edits"])]) for K in Ks]
sel = "+".join("eq(n\\,%d)" % x for x in sorted(set(ss)))
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(refdir, "tas3180m.mkv"), "-map", "0:v:0",
                      "-vf", "select='%s',scale=256:224" % sel, "-fps_mode", "passthrough",
                      "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
fr = {x: raw[i * 256 * 224 * 3:(i + 1) * 256 * 224 * 3] for i, x in enumerate(sorted(set(ss)))}
W = Image.new("RGB", (256 * 4, 224 * ((len(Ks) + 3) // 4)))
for i, x in enumerate(ss):
    W.paste(Image.frombytes("RGB", (256, 224), fr[x]), ((i % 4) * 256, (i // 4) * 224))
W.save(out)
