#!/usr/bin/env python3
"""Extend the re-timed TAS past its last edit with the original movie, shifted by the edits' net.

    extend_rs.py OUT.script.txt [--recomp corpus/inputs/tas3180m-recomp.script.txt]
                 [--movie corpus/inputs/tas3180m.script.txt] [--edits corpus/inputs/tas3180m-recomp.edits.json]

Frames 1..in_step_to come from the re-timed script; after that, our frame K takes the original
movie's frame K - net (net = sum of the edits' shifts, +46 for the committed 10 edits). The pad held
at the seam is restated on the first extended frame. Inputs only (no ROM data). Used to run the
movie past 51,874 against the BizHawk 1.11.6 reference (docs/research/09).
"""
import argparse
import json


def read(path):
    rows = []
    for line in open(path):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        f, pads = line.split(None, 1)
        rows.append((int(f), pads))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--recomp", default="corpus/inputs/tas3180m-recomp.script.txt")
    ap.add_argument("--movie", default="corpus/inputs/tas3180m.script.txt")
    ap.add_argument("--edits", default="corpus/inputs/tas3180m-recomp.edits.json")
    ap.add_argument("--seam", type=int, default=0,
                    help="switch to the shifted movie after this frame (default: the edits' in_step_to); "
                         "an earlier seam drops later press moves, which keep the net shift")
    a = ap.parse_args()
    ed = json.load(open(a.edits))
    seam = a.seam or ed["in_step_to"]
    net = sum(e.get("shift", 0) for e in ed["edits"])
    head = [(f, p) for f, p in read(a.recomp) if f <= seam]
    movie = read(a.movie)
    first = seam + 1 - net                      # movie frame that becomes our seam + 1
    held = [p for f, p in movie if f <= first and not p.startswith("2:")]
    tail = [(seam + 1, held[-1] if held else "-")]
    tail += [(f + net, p) for f, p in movie if f > first]
    with open(a.out, "w") as fh:
        fh.write(f"# tas3180m-recomp to {seam}, then the original movie shifted by +{net} (extend_rs.py)\n")
        for f, p in head + tail:
            fh.write(f"{f} {p}\n")
    print(f"seam {seam}, net {net:+d}, movie frame {first} -> our {seam + 1}, {len(head)} + {len(tail)} lines")


if __name__ == "__main__":
    main()
