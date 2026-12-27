#!/usr/bin/env python3
"""Compare per-instruction start clocks of two runs (from the Valken port's harness).

  tools/oracle/cycalign.py REF.log CAND.log [N=12]

Both logs come from gh-verify with SNESRECOMP_CYC_WATCH=LO-HI (hex pc24) and
SNESRECOMP_CYC_WATCH_FRAMES=F0-F1: interpreted instructions print "[cyc] ... master_delta=D now=T"
(start = T - D), compiled ones "[acyc] ... start=T" (region-paced code calls cpu_aot_insn_begin per
instruction). The two streams are paired by position; prints the first N differing pairs and the
context of the first run of 3 consecutive differences (a persistent drift, not a one-off).
"""
import re
import sys


def load(p):
    out = []
    for line in open(p, errors="replace"):
        m = re.search(r"\[cyc\] f=(\d+) pc=\$(\w+).*master_delta=(\d+) now=(\d+)", line)
        if m:
            out.append((int(m.group(1)), m.group(2), int(m.group(4)) - int(m.group(3))))
            continue
        m = re.search(r"\[acyc\] f=(\d+) pc=\$(\w+) start=(\d+)", line)
        if m:
            out.append((int(m.group(1)), m.group(2), int(m.group(3))))
    return out


a, b = load(sys.argv[1]), load(sys.argv[2])
limit = int(sys.argv[3]) if len(sys.argv) > 3 else 12
print(f"{len(a)} / {len(b)} instructions")
n = 0
for i, (x, y) in enumerate(zip(a, b)):
    if x != y:
        print(i, x, y)
        n += 1
        if n >= limit:
            break
print("--- persistent (3 in a row)")
run = 0
for i, (x, y) in enumerate(zip(a, b)):
    run = run + 1 if x != y else 0
    if run == 3:
        for j in range(max(0, i - 12), min(len(a), len(b), i + 3)):
            print(j, a[j], b[j])
        break
