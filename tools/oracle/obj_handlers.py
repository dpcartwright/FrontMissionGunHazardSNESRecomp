#!/usr/bin/env python3
"""Object handlers seen in WRAM dumps (gh-verify GH_DUMP_EVERY), against the compiled roots.

  tools/oracle/obj_handlers.py GEN_DIR 'DUMP_GLOB' [...]

The object walkers at $C1:0003/$C1:0053 (slots $0100-$02BF, $08C0-$143F) and $C1:007B (slots
$02C0-$08BF) step 0x40-byte slots; a slot's first word is its handler in bank $C1 (entered by
PEA/DEC/PHA/RTS, so captures never record it as a call). Prints each distinct handler with the
number of dumps it was seen in and whether GEN_DIR has a compiled function starting there.
"""
import glob
import re
import sys
from collections import Counter


def main():
    gen, globs = sys.argv[1], sys.argv[2:]
    compiled = set()
    for f in glob.glob(gen + "/*.c"):
        for m in re.finditer(r"RecompReturn (?:bank_|sub_)([0-9A-F]{2})_?([0-9A-Fa-f]{4})_M", open(f).read()):
            compiled.add(int(m.group(1) + m.group(2), 16))
    seen = Counter()
    for g in globs:
        for f in glob.glob(g):
            m = open(f, "rb").read(0x2000)
            for lo, hi in ((0x0100, 0x02C0), (0x02C0, 0x08C0), (0x08C0, 0x1440)):
                for s in range(lo, hi, 0x40):
                    h = m[s] | m[s + 1] << 8
                    if h:
                        seen[(lo, h)] += 1
    print(f"{len(compiled)} compiled entry points in {gen}")
    for (lo, h), n in sorted(seen.items()):
        print(f"range {lo:04X} handler C1:{h:04X} dumps {n:4d} {'compiled' if 0xC10000 | h in compiled else '-'}")


if __name__ == "__main__":
    main()
