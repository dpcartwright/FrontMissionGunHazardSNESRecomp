#!/usr/bin/env python3
"""Interpreted work in a coverage capture (from the Valken port's harness).

  tools/oracle/costs.py CAPTURE.json [N=15]

Prints the capture's interpreted instruction and guest-cycle totals (its cost rows: work the
interpreter did, by routine entry) and the top N entries by guest cycles. Read the raw capture,
not the stripped file (strip_capture.py empties costs). Compare against the same input replayed by
the interpreter-only build for the interpreted share."""
import json
import sys

d = json.load(open(sys.argv[1]))
n = int(sys.argv[2]) if len(sys.argv) > 2 else 15
rows = sorted(d["costs"], key=lambda c: -c.get("guest_cycles", 0))
ins = sum(c.get("interpreted_instructions", 0) for c in rows)
cyc = sum(c.get("guest_cycles", 0) for c in rows)
print("insns=%d cycles=%d rows=%d" % (ins, cyc, len(rows)))
acc = 0
for c in rows[:n]:
    acc += c["guest_cycles"]
    print("  %s %s ins=%d cyc=%d %.1f%% cum %.1f%%" % (c["target_pc24"], c["entry_mx"], c["interpreted_instructions"],
                                                     c["guest_cycles"], 100 * c["guest_cycles"] / max(cyc, 1),
                                                     100 * acc / max(cyc, 1)))
