#!/usr/bin/env python3
"""Shortest decoded path from a function entry to a PC (e.g. a "brk_at" site), with widths.

decode_path.py ROM MANIFEST ENTRY TARGET [--trace FLAGTRACE]
Decodes ENTRY at m0x0 with the manifest's callee exit modes, BFS to the first key at TARGET, prints
"pc m x" along the path. With a v087ref-p trace ("f pc V H m x"), marks each path PC as seen in the
reference (and with which widths), so the first unseen / width-mismatched step names the misdecode.
Addresses and flags only.
"""
import json, os, sys
from collections import deque
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "external", "snesrecomp"))
from recompiler import snes65816 as s  # noqa: E402
from recompiler.v2 import decoder as dec  # noqa: E402

import snes65816 as ds  # noqa: E402  the decoder's own instance (it imports top-level snes65816)

for _m in (s, ds):
    _m.set_rom_mapping(_m.ROM_MAP_HIROM)  # Gun Hazard is HiROM; both default to LoROM

rom = open(sys.argv[1], 'rb').read()
man = json.load(open(sys.argv[2]))
entry, target = int(sys.argv[3], 16), int(sys.argv[4], 16)
ref = {}
if '--trace' in sys.argv:
    for line in open(sys.argv[sys.argv.index('--trace') + 1]):
        p = line.split()
        if len(p) >= 6:
            ref.setdefault(int(p[1], 16), set()).add((int(p[4]), int(p[5])))
cem = {}
for k, v in man['exit_modes'].items():
    pc, mode = k.split(':')
    for pc24 in (int(pc, 16), int(pc, 16) & 0x3FFFFF):  # both bank forms (see fold below)
        cem[(pc24, int(mode[1]), int(mode[3]))] = (v['m'], v['x'])
g = dec.decode_function(rom, entry >> 16, entry & 0xFFFF, 0, 0, callee_exit_mx=cem)
fold = lambda pc: pc & 0x3FFFFF
start = [k for k in g.insns if fold(k.pc) == fold(entry)]
prev = {k: None for k in start}
q = deque(start); hit = None
while q:
    k = q.popleft()
    if fold(k.pc) == fold(target): hit = k; break
    for s in g.insns[k].successors if k in g.insns else []:
        if s not in prev: prev[s] = k; q.append(s)
if hit is None:
    print('target not reached; keys', len(g.insns)); sys.exit(1)
path = []
while hit is not None: path.append(hit); hit = prev[hit]
for k in reversed(path):
    r = ref.get(k.pc | 0xC00000)
    mark = '' if not ref else ('REF ' + ','.join(f'm{a}x{b}' for a, b in sorted(r)) if r else 'not-in-ref')
    print(f'{k.pc | 0xC00000:06X} m{k.m} x{k.x} {mark}')
