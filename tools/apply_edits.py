#!/usr/bin/env python3
"""Apply a recorded re-timing edit list to a host input script.

    tools/apply_edits.py SCRIPT EDITS.json OUT.script.txt [--sha256 HEX]

EDITS.json is what tools/resync.py records ({"edits": [{"at", "shift"[, "nudge"]}, ...]}),
applied in the recorded order and cut at its "in_step_to" frame: "shift" inserts (d > 0) or drops (d < 0) hold frames at "at",
"nudge" moves the input change at "at" by d frames. With --sha256 the output must match.

This rebuilds corpus/inputs/tas3180m-recomp.script.txt from the movie's converted input and
corpus/inputs/tas3180m-recomp.edits.json without the reference video (TESTING.md section 4).
The input-script functions are copies of tools/resync.py's, which cannot be imported
without the decoded reference video.
"""
import hashlib
import json
import sys

import numpy as np

NAMES = ["B", "Y", "SELECT", "START", "UP", "DOWN", "LEFT", "RIGHT", "A", "X", "L", "R"]
BIT = {n: 1 << i for i, n in enumerate(NAMES)}


def parse_script(path):
    ev = {0: [], 1: []}
    for line in open(path):
        line = line.split("#")[0].strip()
        if not line:
            continue
        f, rest = line.split(None, 1)
        pad = 0
        if rest[:2] == "2:":
            pad, rest = 1, rest[2:]
        m = 0 if rest.strip() == "-" else sum(BIT[n] for n in rest.strip().split("+"))
        ev[pad].append((int(f), m))
    n = max(f for p in ev.values() for f, _ in p) + 1
    pads = np.zeros((2, n + 1), dtype=np.uint16)   # index = movie frame (1-based), [0] unused
    for p in (0, 1):
        cur, last = 0, 1
        for f, m in sorted(ev[p]):
            pads[p, last:f] = cur
            cur, last = m, f
        pads[p, last:] = cur
    return pads


def names(m):
    return "+".join(n for n in NAMES if m & BIT[n]) or "-"


def write_script(pads, path, first=1, rebase=0):
    """Change points from movie frame `first` on, frame numbers minus `rebase`."""
    out = []
    for p in (0, 1):
        pre = "" if p == 0 else "2:"
        prev = None
        for f in range(first, pads.shape[1]):
            m = int(pads[p, f])
            if m != prev:
                out.append((f - rebase, f"{f - rebase} {pre}{names(m)}"))
                prev = m
    out.sort(key=lambda t: t[0])
    with open(path, "w") as fh:
        fh.write("\n".join(s for _, s in out) + "\n")


def shift(pads, at, d):
    """d > 0: insert d frames holding the state of frame at-1 before frame `at` (later inputs
    move d frames later). d < 0: drop frames at..at-d-1 (later inputs move earlier)."""
    if d > 0:
        hold = np.repeat(pads[:, at - 1:at], d, axis=1)
        return np.concatenate([pads[:, :at], hold, pads[:, at:]], axis=1)
    return np.concatenate([pads[:, :at], pads[:, at - d:]], axis=1)


def nudge(pads, at, d):
    """Move the input change at frame `at` by d frames (d > 0 later, d < 0 earlier) and leave the
    timeline after the next hold stretch untouched: the d frames are taken from (or given back to)
    the first later stretch that repeats its predecessor for |d| frames. None if there is none."""
    n = pads.shape[1]
    k = abs(d)
    if d < 0 and (at - k < 1 or (pads[:, at - k:at] != pads[:, at - k - 1:at - k]).any()):
        return None                     # the frames before the change are not a plain hold
    lo = at + 1 if d < 0 else at + 1
    for q in range(lo + 1, n - k):
        if (pads[:, q:q + k] == pads[:, q - 1:q]).all():
            break
    else:
        return None
    if d > 0:   # insert k holds before `at`, drop k hold frames at q (q is shifted by k)
        p = np.concatenate([pads[:, :at], np.repeat(pads[:, at - 1:at], k, axis=1), pads[:, at:]], axis=1)
        return np.concatenate([p[:, :q + k], p[:, q + 2 * k:]], axis=1)
    p = np.concatenate([pads[:, :at - k], pads[:, at:]], axis=1)    # drop k holds before `at`
    q -= k
    return np.concatenate([p[:, :q], np.repeat(p[:, q - 1:q], k, axis=1), p[:, q:]], axis=1)


def main():
    a = sys.argv[1:]
    if len(a) < 3:
        sys.exit(__doc__)
    script, edits_path, out = a[:3]
    pads = parse_script(script)
    rec = json.load(open(edits_path))
    for e in rec["edits"]:
        if e.get("nudge"):
            moved = nudge(pads, e["at"], e["nudge"])
            if moved is None:
                sys.exit(f"apply_edits: the press move at {e['at']} does not apply")
            pads = moved
        elif e["shift"]:
            pads = shift(pads, e["at"], e["shift"])
    if rec.get("in_step_to"):          # the recording ends where the run was last in step
        pads = pads[:, :rec["in_step_to"] + 1]
    write_script(pads, out)
    digest = hashlib.sha256(open(out, "rb").read()).hexdigest()
    print(f"{out}: sha256 {digest}")
    if "--sha256" in a and digest != a[a.index("--sha256") + 1].lower():
        sys.exit("apply_edits: sha256 mismatch")


if __name__ == "__main__":
    main()
