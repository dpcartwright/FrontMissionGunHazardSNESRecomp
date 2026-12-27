#!/usr/bin/env python3
"""Turn a host input script (`<frame> [2:]BUTTONS`) into a play-server session directory.

    tools/script_to_session.py SCRIPT OUTDIR [--frames N] [--poke-add F:ADDR:DELTA[,...]] [--allow-opposing] [--hdma-v087 PHASE]

OUTDIR gets inputs.bin (one little-endian u16 pad-1 word a frame, from frame 1), meta.json
(start_frame 0) and an empty checks.txt: the layout web/server/serve.py records and gh-verify
replays (web/src/verify.c). Write the reference hashes with the interpreter-only verifier
(GH_WRITE_CHECKS=OUTDIR/checks.txt gh-verify ROM OUTDIR), then any compiled build must match them.

The browser core takes pad 1 only. Pad-2 input (TAS 3180M: 174 frames at 296,433-298,002) is
dropped and reported; such a session is still a valid differential test, not a movie replay.

--poke-add records state corrections in meta.json ("poke_add"), which gh-verify applies through the
runtime's GH_POKE_ADD (web/src/verify.c). Only the TAS gate past 51,874 uses it (research 09).
--allow-opposing sets meta.json "allow_opposing": "1": gh-verify then plays Left+Right / Up+Down as
given, as BizHawk did when the movie was recorded (the page's core cancels them; research 09).
--hdma-v087 PHASE sets meta.json "hdma_v087": gh-verify then uses bsnes v087's HDMA overhead (patch 0014).
"""
import json
import os
import struct
import sys

NAMES = ["B", "Y", "SELECT", "START", "UP", "DOWN", "LEFT", "RIGHT", "A", "X", "L", "R"]
BIT = {n: 1 << i for i, n in enumerate(NAMES)}


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    ev, p2 = [], 0
    for line in open(a[0]):
        line = line.split("#")[0].strip()
        if not line:
            continue
        f, rest = line.split(None, 1)
        rest = rest.strip()
        if rest[:2] == "2:":
            p2 += rest[2:] != "-"
            continue
        ev.append((int(f), 0 if rest == "-" else sum(BIT[n] for n in rest.split("+"))))
    ev.sort()
    n = int(a[a.index("--frames") + 1]) if "--frames" in a else ev[-1][0]
    words, cur, i = [], 0, 0
    for f in range(1, n + 1):
        while i < len(ev) and ev[i][0] <= f:
            cur = ev[i][1]
            i += 1
        words.append(cur)
    os.makedirs(a[1], exist_ok=True)
    with open(os.path.join(a[1], "inputs.bin"), "wb") as fh:
        fh.write(struct.pack(f"<{len(words)}H", *words))
    meta = {"start_frame": 0, "source": os.path.basename(a[0])}
    if "--poke-add" in a:
        meta["poke_add"] = a[a.index("--poke-add") + 1]
    if "--hdma-v087" in a:
        meta["hdma_v087"] = a[a.index("--hdma-v087") + 1]
    if "--allow-opposing" in a:
        meta["allow_opposing"] = "1"
    json.dump(meta, open(os.path.join(a[1], "meta.json"), "w"))
    open(os.path.join(a[1], "checks.txt"), "w").close()
    print(f"{n} frames -> {a[1]}" + (f" (dropped {p2} pad-2 events)" if p2 else ""))


if __name__ == "__main__":
    main()
