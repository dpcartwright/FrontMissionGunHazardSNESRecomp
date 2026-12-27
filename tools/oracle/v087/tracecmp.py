#!/usr/bin/env python3
"""Instruction-level timing comparison: v087ref trace (V087_TRACE: "f pc V H") against the port's
interpreter trace (SNESRECOMP_INTERP_CTRACE: "[ctrace] f= pc= op= mc=", seed build = all interpreted).

    tracecmp.py V087_TRACE PORT_TRACE [--anchor-frame F] [--top 25]

Both traces are walked in lockstep from a common anchor: the first instruction of v087 frame F at
V >= 225 (the NMI handler entry), matched to the port occurrence of that PC whose next 200 PCs agree.
For every instruction executed by both, the clock to the next instruction is compared (v087: beam
V*1364+H, frame wraps added; port: master clock). Output: the accumulated drift (port minus v087)
and the PCs that account for it, as addresses and counts only (no listing).
"""
import argparse, collections, re, sys

ap = argparse.ArgumentParser()
ap.add_argument("v"); ap.add_argument("p")
ap.add_argument("--anchor-frame", type=int, default=None); ap.add_argument("--top", type=int, default=25)
ap.add_argument("--show-first", type=int, default=0)
a = ap.parse_args()

V = []  # (frame, pc, clock)
wrap = 0; last_v = None
for line in open(a.v):
    f, pc, vv, hh = line.split()
    vv, hh = int(vv), int(hh)
    if last_v is not None and vv < last_v - 100: wrap += 262 * 1364
    last_v = vv
    V.append((int(f), int(pc, 16), wrap + vv * 1364 + hh, vv))
P = []
rx = re.compile(r"f=(\d+) pc=([0-9A-Fa-f]+) op=[0-9A-Fa-f]+ mc=(\d+)")
for line in open(a.p):
    m = rx.search(line)
    if m:
        e = (int(m.group(1)), int(m.group(2), 16), int(m.group(3)))
        if P and P[-1][1:] == e[1:]: continue  # an instruction replayed by the bridge is logged twice
        P.append(e)

af = a.anchor_frame if a.anchor_frame is not None else V[0][0] + 1
i0 = next(i for i, x in enumerate(V) if x[0] == af and x[3] >= 225)
pidx = collections.defaultdict(list)
for j, x in enumerate(P): pidx[x[1]].append(j)
for iv in range(i0, i0 + 400):
    seq = [x[1] for x in V[iv:iv + 200]]
    cands = [j for j in pidx.get(V[iv][1], []) if [y[1] for y in P[j:j + 200]] == seq]
    if cands: break
else:
    sys.exit("no common 200-instruction sequence near the anchor")
best = None
for jp in cands:
    i, j = iv, jp
    while i + 1 < len(V) and j + 1 < len(P) and V[i][1] == P[j][1]: i += 1; j += 1
    if best is None or i - iv > best[2]: best = (jp, j, i - iv)
jp, jend, n = best
print(f"anchor pc {V[iv][1]:06X}: v087 frame {af}, port frame {P[jp][0]} (candidates {len(cands)}); "
      f"lockstep for {n} instructions" + (f", then v087 {V[iv+n][1]:06X} vs port {P[jp+n][1]:06X}" if iv + n < len(V) and jp + n < len(P) else ""))
acc = collections.Counter(); cnt = collections.Counter(); kinds = collections.defaultdict(collections.Counter)
# Lockstep with resync: on a PC mismatch, find the nearest (di, dj) after which 30 PCs agree.
i, j = iv, jp
matched_drift = 0; gaps = []; shown = 0; nmatch = 0
def agree(i, j, k=30):
    return all(i + t < len(V) and j + t < len(P) and V[i + t][1] == P[j + t][1] for t in range(k))
while i + 1 < len(V) and j + 1 < len(P):
    if V[i][1] == P[j][1] and V[i + 1][1] == P[j + 1][1]:
        dv = V[i + 1][2] - V[i][2]; dp = P[j + 1][2] - P[j][2]; d = dp - dv; pc = V[i][1]
        cnt[pc] += 1; nmatch += 1
        if d:
            acc[pc] += d; kinds[pc][d] += 1; matched_drift += d
            if shown < a.show_first:
                shown += 1; print(f"  pc {pc:06X} v087 {dv} port {dp} (V {V[i][3]})")
        i += 1; j += 1; continue
    # divergence after instruction i/j: search for resync
    best = None
    for s_ in range(1, 6000):
        for di in range(0, s_ + 1):
            dj = s_ - di
            if i + 1 + di < len(V) and j + 1 + dj < len(P) and agree(i + 1 + di, j + 1 + dj):
                best = (di, dj); break
        if best: break
    if not best: break
    di, dj = best
    ni, nj = i + 1 + di, j + 1 + dj
    tv = V[ni][2] - V[i][2]; tp = P[nj][2] - P[j][2]
    gaps.append((V[i][1], V[i][3], di, dj, tv, tp))
    i, j = ni, nj
print(f"matched {nmatch} instructions: drift {matched_drift:+d}; gaps {len(gaps)}: drift {sum(g[5]-g[4] for g in gaps):+d}")
for g in gaps[:40]:
    print(f"  gap after {g[0]:06X} (V {g[1]}): v087 {g[2]} instr / {g[4]} clk, port {g[3]} instr / {g[5]} clk, diff {g[5]-g[4]:+d}")
print("top PCs by |accumulated difference| (pc: sum over count; distribution)")
for pc, s_ in sorted(acc.items(), key=lambda t: -abs(t[1]))[:a.top]:
    print(f"  {pc:06X}: {s_:+d} over {cnt[pc]}  {dict(kinds[pc].most_common(4))}")
