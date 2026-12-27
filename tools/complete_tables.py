#!/usr/bin/env python3
"""Complete captured jump tables statically: the entries no recorded play has reached yet.

  tools/complete_tables.py ROM IDENTITY_PROFILE OUT PROFILE... [--report]

Gun Hazard dispatches most per-object, per-scene and per-command code through `JMP (abs,X)` /
`JSR (abs,X)` tables. A capture lists only the entries the run took (the TAS reaches about a
ninth of the game), so late-game handlers stay interpreted. For every capture site whose
instruction is one of those two, this reads the table from ROM (program bank, as the CPU does):
  - it ends at the first slot at or past the lowest entry that points beyond the table start
    (tables sit just before their handlers), at a 0000/FFFF entry, an entry pointing into the
    table itself, an entry outside the captured targets' neighbourhood (their span, widened by
    the span or 0x400), or an entry whose first byte is BRK/COP/WDM/STP; 256 entries at most;
  - interleaved record tables (bases under 16 bytes apart in one bank) are skipped;
  - it is used only if it contains every target captured at that site (otherwise the extent rule
    is wrong for it, and the site is reported and skipped);
  - each entry not captured yet becomes a discovery at that site with the site's captured entry
    widths (the dispatcher's widths are the handler's: no width change in between).
The generator promotes only rows with execution evidence, so each row claims one observed hit
(`observed_hits` 1, `fallback_reason` "static_table" marks it as harvested, not seen). `JMP` table
targets still need a declared function boundary to be promoted (generator rule); `JSR` targets do
not. Speculative entries cost nothing at run time if wrong: a variant is entered only by a dispatch
with the same widths. Differential tests gate the result. Output goes in historical_profiles,
with the identity (ROM digest, mapper, module) of IDENTITY_PROFILE.
"""
import copy
import json
import sys


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    if len(a) < 4:
        sys.exit(__doc__)
    rom = open(a[0], "rb").read()
    ident = json.load(open(a[1]))
    out_path, profiles = a[2], a[3:]
    report = "--report" in sys.argv

    def rd16(bank, addr):
        off = ((bank & 0x3F) << 16) | addr
        return rom[off] | (rom[off + 1] << 8)

    ds = []
    for p in profiles:
        ds += json.load(open(p))["discoveries"]
    sites = {}
    for d in ds:
        if d["site_kind"] in ("goto_gap", "call_gap") and int(d["target_pc24"], 16) >> 16 not in (0x7E, 0x7F):
            sites.setdefault(d["site_pc24"], []).append(d)
    known = {(d["target_pc24"], d["entry_mx"]) for d in ds}
    bases = set()
    for site in sites:
        pc = int(site, 16)
        o = ((pc >> 16 & 0x3F) << 16) | (pc & 0xFFFF)
        if pc >> 16 >= 0xC0 and rom[o] in (0x7C, 0xFC):
            bases.add((pc >> 16, rom[o + 1] | rom[o + 2] << 8))
    new, used, skipped = [], 0, []
    for site, caps in sorted(sites.items()):
        pc = int(site, 16)
        bank, addr = pc >> 16, pc & 0xFFFF
        if bank < 0xC0:
            continue
        op = rom[((bank & 0x3F) << 16) | addr]
        if op not in (0x7C, 0xFC):          # JMP (abs,X) / JSR (abs,X)
            continue
        base = rd16(bank, addr + 1)
        if any(b2 == bank and 0 < abs(x - base) < 16 for b2, x in bases):
            skipped.append((site, 0, ["interleaved table family"]))
            continue
        capt16 = [int(d["target_pc24"], 16) & 0xFFFF for d in caps]
        margin = max(0x400, max(capt16) - min(capt16))
        lo, hi = min(capt16) - margin, max(capt16) + margin
        entries, limit = [], 0x10000
        for i in range(256):
            slot = base + 2 * i
            if slot >= limit or slot > 0xFFFE:
                break
            e = rd16(bank, slot)
            if e in (0, 0xFFFF) or base <= e < slot + 2 or not lo <= e <= hi:
                break
            if rom[((bank & 0x3F) << 16) | e] in (0x00, 0x02, 0x42, 0xDB):   # BRK COP WDM STP
                break
            entries.append(e)
            if e > base:
                limit = min(limit, e)
        targets = {(bank << 16) | e for e in entries}
        capt = {int(d["target_pc24"], 16) for d in caps}
        if not capt <= targets:
            skipped.append((site, len(entries), sorted(hex(x) for x in capt - targets)[:4]))
            continue
        used += 1
        mxs = sorted({d["entry_mx"] for d in caps})
        added = 0
        for t in sorted(targets - capt):
            for mx in mxs:
                key = ("0x%06X" % t, mx)
                if key in known:
                    continue
                d = copy.deepcopy(caps[0])
                d.update(target_pc24=key[0], entry_mx=mx, observed_hits=1, completed_hits=0,
                         bail_hits=0, yielded_hits=0, pending_hits=0, fallback_reason="static_table")
                new.append(d)
                known.add(key)
                added += 1
        if report:
            print(f"{site} {'JMP' if op == 0x7C else 'JSR'} (${base:04X},X): {len(entries)} entries, "
                  f"{len(capt)} captured, +{added} {mxs}")
    for s in skipped:
        print(f"skipped {s[0]}: table of {s[1]} does not hold captured {s[2]}")
    for i, d in enumerate(new):
        d["sequence"] = 900000000 + i
    out = {k: ident[k] for k in ident if k not in ("discoveries", "costs", "ram_routines")}
    out.update(discoveries=new, costs=[], ram_routines=[])
    json.dump(out, open(out_path, "w"), indent=1)
    print(f"{used} tables, {len(new)} new entries -> {out_path}; {len(skipped)} sites skipped")


if __name__ == "__main__":
    main()
