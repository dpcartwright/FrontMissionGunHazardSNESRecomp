#!/usr/bin/env python3
"""Attribute a capture's interpreted cycles to the analyser's variants.

  tools/oracle/attribute.py CAPTURE.json MANIFEST.json [N=25]

MANIFEST is the native analysis manifest kept by lle_reasons.py (/tmp/gh-manifest.json). Each cost
row (interpreter work by pc) goes to every variant whose [min_pc24, max_pc24] span holds it, else
to "no variant" (code no root reaches). Prints cycles by disposition, by LLE-only reason, and the
top LLE-only variants and uncovered pcs.
"""
import bisect
import collections
import json
import sys

cap = json.load(open(sys.argv[1]))
m = json.load(open(sys.argv[2]))
n = int(sys.argv[3]) if len(sys.argv) > 3 else 25
nodes = m.get("nodes", m)
nodes = list(nodes.values()) if isinstance(nodes, dict) else nodes
spans = sorted(((int(v["min_pc24"]), int(v["max_pc24"]), v) for v in nodes if "min_pc24" in v), key=lambda s: s[:2])
starts = [s[0] for s in spans]
by_disp, by_reason, by_node, uncovered, by_aot = (collections.Counter() for _ in range(5))
total = 0
for c in cap["costs"]:
    pc, cyc = int(c["target_pc24"], 16), c.get("guest_cycles", 0)
    total += cyc
    hits = [v for lo, hi, v in spans[:bisect.bisect_right(starts, pc)] if lo <= pc <= hi]
    if not hits:
        by_disp["no variant"] += cyc
        uncovered[pc & ~0x3F] += cyc
        continue
    d = "lle_only" if any(v["disposition"] == "lle_only" for v in hits) else hits[0]["disposition"]
    by_disp[d] += cyc
    if d != "lle_only":
        v = min(hits, key=lambda v: int(v["max_pc24"]) - int(v["min_pc24"]))
        by_aot["%06X m%d x%d" % (v["key"]["pc24"], v["key"]["m"], v["key"]["x"])] += cyc
    if d == "lle_only":
        v = next(v for v in hits if v["disposition"] == "lle_only")
        k = v["key"] if isinstance(v["key"], str) else "%06X m%d x%d" % (v["key"]["pc24"], v["key"]["m"], v["key"]["x"])
        by_node[k] += cyc
        for r in v.get("reasons", []):
            by_reason[r.split(":")[0]] += cyc
pct = lambda x: "%5.1f%%" % (100 * x / max(total, 1))
print("cycles", total)
for k, v in by_disp.most_common():
    print(" ", pct(v), k)
print("LLE-only by reason (a variant counts under each of its reasons):")
for k, v in by_reason.most_common(n):
    print(" ", pct(v), k)
print("LLE-only variants:")
for k, v in by_node.most_common(n):
    print(" ", pct(v), k)
print("AOT-eligible variants still interpreted (smallest span holding the pc):")
for k, v in by_aot.most_common(n):
    print(" ", pct(v), k)
print("uncovered 64-byte blocks:")
for k, v in uncovered.most_common(n):
    print(" ", pct(v), "%06X" % k)
