#!/usr/bin/env python3
"""tools/oracle/capstrip.py CAPDIR ANCHOR OUT.png K... : full-size captures of movie frames K, 4 per row."""
import sys
from PIL import Image
cap, A = sys.argv[1], int(sys.argv[2]); Ks = [int(k) for k in sys.argv[4:]]
W = Image.new("RGB", (256*4, 224*((len(Ks)+3)//4)))
for i,K in enumerate(Ks):
    W.paste(Image.open(f"{cap}/frame_{K-A:06d}.png").convert("RGB"), ((i%4)*256, (i//4)*224))
W.save(sys.argv[3])
