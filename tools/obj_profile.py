#!/usr/bin/env python3
"""Seed the object handlers as compiled roots (they are entered by RTS, so captures miss them).

  tools/obj_profile.py ROM IDENTITY_PROFILE OUT 'DUMP_GLOB'...

The object walkers step slots (D = slot, 16-bit A/X/Y) and enter each slot's handler, the slot's
first word, in bank $C1 with `PEA ret; DEC; PHA; RTS`: $C1:0053 the 0x40-byte slots $0100-$02BF
and $08C0-$143F (RTS at $C1:0072), $C1:007B the 0x30-byte slots $02C0-$08BF (RTS at $C1:009A). The interpreter runs that dispatch, so no capture records a call
and the handlers stay interpreted: bank $C1 was 44 % of the interpreted cycles of the JP TAS
session. This reads the handler words from WRAM dumps (gh-verify GH_DUMP_EVERY / GH_DUMP_PATH)
and writes one call discovery per handler at the dispatch site, with the walker's widths (M0X0)
and the number of dumps it was seen in as its hits. Words inside the walker ($C1:0000-00FF) or
whose first byte is BRK/COP/WDM/STP are slot noise and are dropped. Output goes in
historical_profiles with IDENTITY_PROFILE's identity; differential tests gate the result.
"""
import glob
import json
import sys
from collections import Counter

RANGES = ((0x0100, 0x02C0, 0x40, "0xC10072"), (0x02C0, 0x08C0, 0x30, "0xC1009A"),
          (0x08C0, 0x1440, 0x40, "0xC10072"))


def main():
    if len(sys.argv) < 5:
        sys.exit(__doc__)
    rom = open(sys.argv[1], "rb").read()
    ident = json.load(open(sys.argv[2]))
    seen = Counter()
    for g in sys.argv[4:]:
        for f in glob.glob(g):
            m = open(f, "rb").read(0x1440)
            for lo, hi, step, site in RANGES:
                for s in range(lo, hi, step):
                    h = m[s] | m[s + 1] << 8
                    if h >= 0x100 and rom[0x10000 | h] not in (0x00, 0x02, 0x42, 0xDB):
                        seen[(site, h)] += 1
    rows = []
    for i, ((site, h), n) in enumerate(sorted(seen.items())):
        rows.append({"bail_hits": 0, "completed_hits": 0, "emulation": 0, "entry_mx": "M0X0",
                     "fallback_reason": "object_handler", "first_frame": 0, "last_frame": 0,
                     "observed_hits": n, "pending_hits": 0, "sequence": 910000000 + i,
                     "site_kind": "call_gap", "site_pc24": site, "target_pc24": "0x%06X" % (0xC10000 | h),
                     "yielded_hits": 0})
    out = {k: ident[k] for k in ident if k not in ("discoveries", "costs", "ram_routines")}
    out.update(discoveries=rows, costs=[], ram_routines=[])
    json.dump(out, open(sys.argv[3], "w"), indent=1)
    print(f"{len(rows)} object handlers -> {sys.argv[3]}")


if __name__ == "__main__":
    main()
