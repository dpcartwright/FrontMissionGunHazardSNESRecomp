#!/usr/bin/env python3
"""Write a synthetic session for differential tests (tools/difftest.sh).

    tools/mksyn.py PREFIX_SESSION OUTDIR PREFIX_FRAMES FRAMES SEED

The first PREFIX_FRAMES pad words come from PREFIX_SESSION (a TAS session from
tools/script_to_session.py, so the prefix puts the game wherever the movie is at
that frame: field, dialogue, menu or mech fight). After that, scripted play
nobody has recorded: a direction held 20-180 frames (mostly Right, some Left,
Up/Down for ladders and menus), B for 12 of every 90 frames (jump / confirm),
Y every other 6 frames (fire), and rare A, X, L, R and Start. SEED picks the
directions and the rare presses, so seeds take different paths. Output:
OUTDIR/{inputs.bin,meta.json} and an empty checks.txt, the layout
web/server/serve.py records.
"""
import json
import os
import random
import struct
import sys

B, Y, START, UP, DOWN, LEFT, RIGHT, A, X, L, R = 1, 2, 8, 16, 32, 64, 128, 256, 512, 1024, 2048


def main():
    if len(sys.argv) != 6:
        sys.exit(__doc__)
    prefix, out, npre, n, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
    raw = open(os.path.join(prefix, 'inputs.bin'), 'rb').read()
    pads = list(struct.unpack('<%dH' % (len(raw) // 2), raw))[:npre]
    pads += [0] * (npre - len(pads))
    rng = random.Random(seed)
    direction, hold = RIGHT, 0
    for f in range(n - len(pads)):
        if hold <= 0:
            direction = rng.choice([RIGHT, RIGHT, RIGHT, LEFT, LEFT, UP, DOWN, RIGHT | UP, RIGHT | DOWN, 0])
            hold = rng.randint(20, 180)
        hold -= 1
        pad = direction
        if (f // 6) % 2 == 0:
            pad |= Y
        if f % 90 < 12:
            pad |= B
        for bit, p in ((A, 0.01), (X, 0.006), (L, 0.004), (R, 0.004), (START, 0.002)):
            if rng.random() < p:
                pad |= bit
        pads.append(pad)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'inputs.bin'), 'wb') as f:
        f.write(struct.pack('<%dH' % len(pads), *pads))
    with open(os.path.join(out, 'meta.json'), 'w') as f:
        json.dump({'sid': os.path.basename(out), 'start_frame': 0, 'parent': None, 'build': 'synthetic',
                   'seed': seed, 'prefix': os.path.basename(prefix), 'prefix_frames': npre}, f)
    open(os.path.join(out, 'checks.txt'), 'w').close()


if __name__ == '__main__':
    main()
