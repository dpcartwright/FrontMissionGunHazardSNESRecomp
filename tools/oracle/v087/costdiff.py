#!/usr/bin/env python3
"""Systematic per-instruction cost differences between a v087ref trace and the port's interpreter trace.

    costdiff.py V087_TRACE PORT_TRACE [--top 30]

Aligns as tracecmp.py (lockstep with resync), then keeps instruction pairs where both durations are
short (< 400 clocks: no interrupt, DMA or long wait inside) and the difference is not a DRAM refresh
(+-40) or an even refresh exchange. For each PC: executions, how many differ, and the differences.
A cost-model error shows as one PC differing by the same small amount nearly every execution.
Addresses and clock counts only.
"""
import argparse, collections, re, sys

ap = argparse.ArgumentParser()
ap.add_argument("v"); ap.add_argument("p"); ap.add_argument("--top", type=int, default=30)
a = ap.parse_args()
V = []; wrap = 0; last = None
for line in open(a.v):
    f, pc, vv, hh = line.split(); vv, hh = int(vv), int(hh)
    if last is not None and vv < last - 100: wrap += 262 * 1364
    last = vv; V.append((int(pc, 16), wrap + vv * 1364 + hh))
rx = re.compile(r"pc=([0-9A-Fa-f]+) op=[0-9A-Fa-f]+ mc=(\d+)"); P = []
for line in open(a.p):
    m = rx.search(line)
    if m:
        e = (int(m.group(1), 16), int(m.group(2)))
        if P and P[-1] == e: continue
        P.append(e)
pidx = collections.defaultdict(list)
for j, x in enumerate(P): pidx[x[0]].append(j)
def agree(i, j, k=30):
    return all(i + t < len(V) and j + t < len(P) and V[i + t][0] == P[j + t][0] for t in range(k))
# start: first v087 instruction with a 30-agreeing port position
i = 0; j = None
while j is None and i < len(V):
    for c in pidx.get(V[i][0], []):
        if agree(i, c): j = c; break
    if j is None: i += 1
stat = collections.defaultdict(collections.Counter); n = collections.Counter()
while i + 1 < len(V) and j + 1 < len(P):
    if V[i][0] == P[j][0] and V[i + 1][0] == P[j + 1][0]:
        dv = V[i + 1][1] - V[i][1]; dp = P[j + 1][1] - P[j][1]
        if dv < 400 and dp < 400:
            n[V[i][0]] += 1
            d = dp - dv
            if d and abs(d) != 40: stat[V[i][0]][d] += 1
        i += 1; j += 1; continue
    best = None
    for s in range(1, 6000):
        for di in range(s + 1):
            if i + 1 + di < len(V) and j + 1 + s - di < len(P) and agree(i + 1 + di, j + 1 + s - di):
                best = (di, s - di); break
        if best: break
    if not best: break
    i += 1 + best[0]; j += 1 + best[1]
tot = sum(sum(d * k for d, k in c.items()) for c in stat.values())
print(f"pairs {sum(n.values())}, net non-refresh difference {tot:+d} clocks")
rank = sorted(stat.items(), key=lambda t: -abs(sum(d * k for d, k in t[1].items())))
for pc, c in rank[:a.top]:
    s = sum(d * k for d, k in c.items())
    print(f"  {pc:06X}: net {s:+d}, differs {sum(c.values())}/{n[pc]}  {dict(c.most_common(5))}")
