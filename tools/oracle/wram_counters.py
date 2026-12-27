#!/usr/bin/env python3
"""Find counters in a series of WRAM dumps (gh-verify GH_DUMP_EVERY=K GH_DUMP_PATH=P, files P.FRAME).

  tools/oracle/wram_counters.py 'GLOB' K

Prints 16-bit words that advance by exactly K every dump (a counter of every frame, lag
frames included), 8-bit bytes that advance by K mod 256, and 16-bit words that advance by
less than K but most of it (counters of game-logic frames, which skip lag frames).
Also prints monotonic bytes that step rarely (story / mission progress candidates).
"""
import glob
import sys

import numpy as np

fs = sorted(glob.glob(sys.argv[1]), key=lambda f: int(f.rsplit(".", 1)[1]))
K = int(sys.argv[2])
M = np.stack([np.frombuffer(open(f, "rb").read()[:0x20000], np.uint8) for f in fs]).astype(np.int64)
fr = [int(f.rsplit(".", 1)[1]) for f in fs]
W16 = M[:, :-1] + 256 * M[:, 1:]
d = np.diff(W16, axis=0) % 65536
d8 = np.diff(M, axis=0) % 256


def name(a):
    return "7E%04X" % a if a < 0x10000 else "7F%04X" % (a - 0x10000)


print(len(fs), "dumps, frames", fr[0], "..", fr[-1])
print("16-bit +K every dump:", [name(a) for a in np.where((d == K).all(axis=0))[0][:20]])
print("8-bit +K%256 every dump:", [name(a) for a in np.where((d8 == K % 256).all(axis=0))[0][:20]])
lg = np.where((((d < K) & (d >= K // 2)).mean(axis=0) > 0.9))[0]
print("16-bit logic-frame-like:", ["%s med %d" % (name(a), np.median(d[:, a])) for a in lg[:30]])
mono = (np.diff(M, axis=0) >= 0).all(axis=0)
nv = np.array([len(np.unique(M[:, a])) for a in range(M.shape[1])])
nch = (np.diff(M, axis=0) != 0).sum(axis=0)
for a in np.where(mono & (nv >= 4) & (nch <= 40) & (M[0] < M[-1]))[0][:40]:
    ch = [(fr[i + 1], int(M[i + 1, a])) for i in range(len(fs) - 1) if M[i + 1, a] != M[i, a]]
    print("progress?", name(a), ch[:12])
