#!/usr/bin/env python3
"""Carry JP coverage discoveries over to the AGTP edition where the code is the same.

  tools/xlate_profile.py JP_ROM AGTP_ROM AGTP_IDENTITY_PROFILE OUT JP_PROFILE...

The English patch changes text, the font routines and a handful of hooks; almost all code is
byte-identical. The re-timed TAS only stays on course on the JP image, so the JP captures reach
far more code than the AGTP ones. Each JP discovery whose target is ROM code with the same
WINDOW bytes in both images (and whose call site, when in ROM, is the same too) is kept; WRAM
targets are dropped (their contents depend on what was copied there). The output takes its
identity (ROM digest, mapper, module) from AGTP_IDENTITY_PROFILE, a capture of the AGTP build, and
goes in the AGTP cfg's historical_profiles: the generator compiles AGTP's own bytes from these
entries; it does not use JP bytes. Differential tests still gate the result.
"""
import json
import sys

WINDOW = 32


def rom_off(pc24):
    bank, addr = pc24 >> 16, pc24 & 0xFFFF
    if bank in (0x7E, 0x7F):
        return None
    if bank >= 0xC0:
        return ((bank - 0xC0) << 16) | addr
    if bank >= 0x80:
        bank -= 0x80
    if bank < 0x40 and addr >= 0x8000:
        return (bank << 16) | addr
    if 0x40 <= bank < 0x7E:
        return ((bank - 0x40) << 16) | addr
    return None


def same(a, b, pc24):
    o = rom_off(pc24)
    return o is not None and o + WINDOW <= len(a) and a[o:o + WINDOW] == b[o:o + WINDOW]


def main():
    if len(sys.argv) < 6:
        sys.exit(__doc__)
    jp, en = open(sys.argv[1], "rb").read(), open(sys.argv[2], "rb").read()
    ident = json.load(open(sys.argv[3]))
    out = dict(ident)
    seen, kept, dropped = set(), [], {"ram": 0, "differs": 0, "dup": 0}
    for path in sys.argv[5:]:
        for d in json.load(open(path))["discoveries"]:
            t = int(d["target_pc24"], 16)
            s = int(d["site_pc24"], 16)
            key = (d["target_pc24"], d["entry_mx"], d.get("site_kind"), d["site_pc24"])
            if key in seen:
                dropped["dup"] += 1
                continue
            if rom_off(t) is None:
                dropped["ram"] += 1
                continue
            if not same(jp, en, t) or (rom_off(s) is not None and not same(jp, en, s)):
                dropped["differs"] += 1
                continue
            seen.add(key)
            kept.append(d)
    out["discoveries"] = kept
    out["distinct_sites"] = len(kept)
    out["costs"] = []
    out["capture_id"] = ident["capture_id"] + "_from_jp"
    json.dump(out, open(sys.argv[4], "w"), indent=1, sort_keys=True)
    print(f"{sys.argv[4]}: {len(kept)} discoveries carried over; dropped {dropped}")


if __name__ == "__main__":
    main()
