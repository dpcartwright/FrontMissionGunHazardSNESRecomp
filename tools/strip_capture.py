#!/usr/bin/env python3
"""Reduce a coverage capture to the analysis seeds regen needs, safe to commit.

    tools/strip_capture.py CAPTURE.json [CAPTURE.jsonl ...] -o port/recomp/coverage/NAME.json

A capture (SNESRECOMP_TIER2_CAPTURE, docs/status/2026-12-20-coverage.md) holds
three things: transfer discoveries (addresses, entry widths, hit counts), cost
rows, and RAM-routine snapshots whose "bytes" are game code copied into WRAM.
The snapshots are ROM-derived and must not enter the repo; the costs belong to
the build that measured them. v2_emit seeds analysis from discoveries only
(recompiler/v2/program_emit.py discover_profile_roots), so this keeps the
checkpoint's schema and identity, the newest row of every discovery (journal
rows included), and empties costs and ram_routines.

Gate: regenerating from the stripped file must give the same program_manifest
as regenerating from the original capture.
"""
import argparse
import json
import sys


def rows(path):
    if path.endswith(".jsonl"):
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue  # a torn final line (capture killed mid-write)
                yield rec
    else:
        with open(path, encoding="utf-8") as f:
            yield json.load(f)


def key(d):
    return (d.get("site_pc24"), d.get("target_pc24"), d.get("entry_mx"),
            d.get("emulation"), d.get("site_kind"), d.get("fallback_reason"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args()

    base = None
    found = {}
    for path in args.inputs:
        for rec in rows(path):
            if "discoveries" in rec:  # a checkpoint
                if base is None:
                    base = rec
                elif rec.get("identity") != base.get("identity"):
                    sys.exit(f"{path}: different build identity; strip captures of one build together")
                found_rows = rec["discoveries"]
            elif isinstance(rec.get("row"), dict) and "target_pc24" in rec["row"]:
                found_rows = [dict(rec["row"], sequence=rec.get("sequence", 0))]  # a journal row
            else:
                continue
            for d in found_rows:
                k = key(d)
                if k not in found or d.get("sequence", 0) >= found[k].get("sequence", 0):
                    found[k] = d
    if base is None:
        sys.exit("no checkpoint (.json) among the inputs: the identity block comes from it")

    out = {k: v for k, v in base.items() if k not in ("costs", "ram_routines", "discoveries")}
    out["discoveries"] = sorted(found.values(), key=lambda d: (d["target_pc24"], d.get("entry_mx", ""),
                                                                 d["site_pc24"], d.get("site_kind", "")))
    out["costs"] = []
    out["ram_routines"] = []
    out["distinct_sites"] = len(out["discoveries"])
    text = json.dumps(out, indent=1, sort_keys=True) + "\n"
    if '"bytes"' in text:
        sys.exit("refusing to write: a 'bytes' field survived")
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"{args.out}: {len(out['discoveries'])} discoveries")


if __name__ == "__main__":
    main()
