#!/usr/bin/env python3
"""Turn v087ref entry lists (V087_ENTRIES) into a coverage profile for the generator.

  tools/oracle/entries_profile.py IDENTITY_PROFILE OUT ENTRIES.txt... [--manifest M.json] [--ijmp-as-call]
      [--kinds call,icall,ijmp,ret] [--exclude-sites HEX,...]

The reference emulator plays the whole movie on course, so its routine entries reach code the
port's own replays never get to (the port drifts off the movie's timeline). Each entry line
("kind site target m x e hits first last", tools/oracle/v087/driver.cpp) becomes a discovery row:
call / icall -> site_kind call_gap, ijmp -> indirect_dispatch (the generator only uses those when
the target is a declared boundary). --ijmp-as-call writes the ijmp rows as call_gap too
(fallback_reason "reference_ijmp"), so JMP (a,X) / JML [a] targets become roots: a tail jump into a
routine that returns to the dispatcher's caller, as h/rts-tables.json does for RTS-dispatched
handlers. ret (an RTS/RTL into an address no call precedes: PEA/PHA dispatch) rows are call_gap
with fallback_reason "reference_ret", like h/rts-tables.json. The differential tests gate both. WRAM targets are dropped. Rows are merged over files by
(kind, site, target, widths). The identity block (ROM digest, mapper, module) is copied from
IDENTITY_PROFILE, a capture of the same edition's build. --manifest (a native analysis manifest,
tools/oracle/lle_reasons.py) prints how many targets no current variant starts at.
"""
import json
import sys

args = sys.argv[1:]
ijmp_call = "--ijmp-as-call" in args
args = [a for a in args if a != "--ijmp-as-call"]
excl = set()
if "--exclude-sites" in args:
    i = args.index("--exclude-sites")
    excl = {int(s, 16) for s in args[i + 1].split(",")}
    del args[i:i + 2]
kinds = {"call", "icall", "ijmp", "ret"}
if "--kinds" in args:
    i = args.index("--kinds")
    kinds = set(args[i + 1].split(","))
    del args[i:i + 2]
manifest = None
if "--manifest" in args:
    i = args.index("--manifest")
    manifest = args[i + 1]
    del args[i:i + 2]
ident_path, out, files = args[0], args[1], args[2:]
ident = json.load(open(ident_path))

rows = {}
for f in files:
    for line in open(f):
        p = line.split()
        if len(p) != 9:
            continue
        kind, site, target = p[0], int(p[1], 16), int(p[2], 16)
        m, x, e, hits, first, last = map(int, p[3:])
        if kind not in kinds or site in excl or target >> 16 in (0x7E, 0x7F):
            continue
        if (target >> 16) & 0x3F == 0 and target & 0xFFFF >= 0xFF00:
            continue  # the interrupt stubs: an interrupt taken right after the transfer, not its target
        k = (kind, site, target, m, x, e)
        r = rows.get(k)
        if r is None:
            rows[k] = [hits, first, last]
        else:
            r[0] += hits
            r[1] = min(r[1], first)
            r[2] = max(r[2], last)

disc = []
seq = 0
for (kind, site, target, m, x, e), (hits, first, last) in sorted(rows.items(), key=lambda kv: kv[1][1]):
    seq += 1
    disc.append({
        "bail_hits": 0, "completed_hits": 0, "emulation": e, "entry_mx": f"M{m}X{x}",
        "fallback_reason": {"ijmp": "reference_ijmp", "ret": "reference_ret"}.get(kind, "missing_entry"), "first_frame": first, "last_frame": last,
        "observed_hits": hits, "pending_hits": 0, "sequence": seq,
        "site_kind": "call_gap" if kind in ("call", "icall", "ret") or ijmp_call else "indirect_dispatch",
        "site_pc24": f"0x{site:06X}", "target_pc24": f"0x{target:06X}", "yielded_hits": 0,
    })
prof = {
    "capture_id": "v087ref-entries", "checkpoint_complete": True, "costs": [], "discoveries": disc,
    "distinct_sites": len(disc), "dropped_cost_samples": 0, "identity": ident["identity"],
    "journal_write_failures": 0, "overflowed_tuples": 0, "ram_routines": [], "ram_routines_overflow": 0,
    "rom_title": ident.get("rom_title", ""), "schema": ident["schema"], "sequence": seq,
    "total_tier_hits": sum(d["observed_hits"] for d in disc),
}
json.dump(prof, open(out, "w"), indent=1)
targets = {(int(d["target_pc24"], 16), d["entry_mx"]) for d in disc}
print(f"{out}: {len(disc)} rows, {len(targets)} distinct (target, widths), "
      f"{sum(1 for d in disc if d['emulation'])} in emulation mode")
if manifest:
    m = json.load(open(manifest))
    nodes = m.get("nodes", m)
    nodes = list(nodes.values()) if isinstance(nodes, dict) else nodes
    have = set()
    for v in nodes:
        k = v.get("key", {})
        if "pc24" in k:
            have.add((int(k["pc24"]), f"M{int(k.get('m', 0))}X{int(k.get('x', 0))}"))
    new = sorted(t for t in targets if t not in have)
    print(f"  {len(new)} (target, widths) with no current variant; {len({t[0] for t in new})} distinct pcs")
