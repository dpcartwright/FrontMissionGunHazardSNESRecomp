#!/usr/bin/env python3
"""Bisect the reference's return-dispatch rows for the one that breaks a session (from the repo root).

  tools/oracle/bisect_ret.py FULL_PROFILE SESSION [--out port/recomp-jp/coverage/e1.json]

FULL_PROFILE: tools/oracle/entries_profile.py output with every kind. The test profile keeps every
non-"ret" row and the "ret" rows of a subset of RTS sites; tools/oracle/quick_dt.sh regenerates JP,
rebuilds and replays SESSION; "0 mismatched" passes. Halves the failing site set while one half alone
fails; prints the culprit site(s), or the smallest set where both halves pass alone (an interaction).
Leaves OUT holding the profile without the culprit sites, and prints them.
"""
import json
import subprocess
import sys

full_path, session = sys.argv[1], sys.argv[2]
out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "port/recomp-jp/coverage/e1.json"
full = json.load(open(full_path))
rows = full["discoveries"]
ret_sites = sorted({r["site_pc24"] for r in rows if r.get("fallback_reason") == "reference_ret"})


def write(keep_sites):
    keep = set(keep_sites)
    p = dict(full)
    p["discoveries"] = [r for r in rows if r.get("fallback_reason") != "reference_ret" or r["site_pc24"] in keep]
    json.dump(p, open(out, "w"), indent=1)


def passes(sites):
    write(sites)
    r = subprocess.run(["bash", "tools/oracle/quick_dt.sh", session], capture_output=True, text=True)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    ok = " 0 mismatched" in last
    print(f"  {len(sites)} sites: {'pass' if ok else 'FAIL'}  {last[-100:]}", flush=True)
    return ok


print(f"{len(ret_sites)} ret sites", flush=True)
cur = ret_sites
culprits = []
if passes(cur):
    print("full set passes: nothing to bisect")
    sys.exit(0)
while len(cur) > 1:
    a, b = cur[:len(cur) // 2], cur[len(cur) // 2:]
    if not passes(a):
        cur = a
    elif not passes(b):
        cur = b
    else:
        # Both halves pass alone: a site in each is needed. Keep b whole and narrow a to the one
        # site that still fails with it, then keep that and narrow b.
        print(f"interaction: both halves of {len(cur)} sites pass alone; narrowing each", flush=True)
        found = []
        for side, other in ((a, b), (b, None)):
            fixed = list(other) if other is not None else found[:]
            s = side
            while len(s) > 1:
                s1, s2 = s[:len(s) // 2], s[len(s) // 2:]
                if not passes(fixed + s1):
                    s = s1
                elif not passes(fixed + s2):
                    s = s2
                else:
                    break
            found += s
            print(f"  narrowed to {s}", flush=True)
        if passes(found):
            print(f"  {found} alone passes: give up, excluding all {len(cur)}", flush=True)
        else:
            cur = found
        break
if len(cur) == 1:
    culprits = cur
    print(f"culprit site: {cur[0]}", flush=True)
rest = [s for s in ret_sites if s not in set(cur)]
write(rest)
print(f"left {out} without {len(cur)} site(s): {','.join(s[2:] for s in cur[:50])}", flush=True)
