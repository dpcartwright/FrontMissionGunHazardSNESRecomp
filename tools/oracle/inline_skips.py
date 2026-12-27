#!/usr/bin/env python3
"""Callees that return past inline argument bytes, from v087ref entry lists.

  tools/oracle/inline_skips.py ENTRIES.txt... [--min-sites 2]

A callee T consumes k inline bytes when, for (nearly) every call site S of T in the trace, the
reference returned to S + len + k (len 3 for JSR, 4 for JSL), which the driver records as a "ret"
row (a return into an address no call precedes). Prints "T k sites matched" for callees where one k
covers at least 90 % of the call sites (and at least --min-sites sites). Addresses and counts only.
"""
import collections
import sys

args = sys.argv[1:]
mins = 2
if "--min-sites" in args:
    i = args.index("--min-sites")
    mins = int(args[i + 1])
    del args[i:i + 2]
sites = collections.defaultdict(set)   # callee -> call sites
rets = set()
for f in args:
    for line in open(f):
        p = line.split()
        if len(p) != 9:
            continue
        if p[0] == "call":
            sites[int(p[2], 16)].add(int(p[1], 16))
        elif p[0] == "ret":
            rets.add(int(p[2], 16))
for t, ss in sorted(sites.items()):
    if len(ss) < mins:
        continue
    best = None
    for k in range(1, 17):
        hit = 0
        for s in ss:
            # JSR is 3 bytes, JSL 4: a long call is one whose target bank differs or is spelled JSL;
            # try both lengths.
            if any(((s & 0xFF0000) | ((s + ln + k) & 0xFFFF)) in rets for ln in (3, 4)):
                hit += 1
        if hit >= 0.9 * len(ss) and (best is None or hit > best[1]):
            best = (k, hit)
    if best:
        print(f"{t:06X} {best[0]} {len(ss)} {best[1]}")
