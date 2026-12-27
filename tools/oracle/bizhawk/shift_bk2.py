#!/usr/bin/env python3
"""Copy a .bk2 with N blank input frames inserted before the first (N > 0) or N frames dropped (N < 0).
    shift_bk2.py IN.bk2 OUT.bk2 N
BizHawk 2.9.1 runs the 1.11.6 movie of 3180M one game frame behind (docs/research/09)."""
import sys
import zipfile

src, dst, n = sys.argv[1], sys.argv[2], int(sys.argv[3])
zi = zipfile.ZipFile(src)
with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zo:
    for item in zi.infolist():
        data = zi.read(item.filename)
        if item.filename == "Input Log.txt":
            lines = data.decode().split("\n")
            k = next(i for i, l in enumerate(lines) if l.startswith("LogKey:")) + 1
            blank = "|..|............|............|"
            lines = lines[:k] + [blank] * n + lines[k:] if n >= 0 else lines[:k] + lines[k - n:]
            data = "\n".join(lines).encode()
        zo.writestr(item, data)
