#!/usr/bin/env python3
"""Functions that can reach a yield primitive through direct calls in an analysis manifest.

yield_closure.py MANIFEST SINKS(hex,...) [--check hex,...] [--only hex,...]
Prints each node pc (bank-normalised to C0..) that transitively calls a sink. Indirect edges are
not followed: a node with an indirect demand is flagged with '?'.
"""
import json, sys
from collections import defaultdict

def norm(pc): return pc | 0xC00000 if pc < 0x400000 else pc
args = sys.argv[1:]
man = json.load(open(args[0])); sinks = {int(s, 16) for s in args[1].split(',')}
opt = {args[i]: args[i+1] for i in range(2, len(args) - 1, 2)}
callers = defaultdict(set); indirect = set(); allpc = set()
for n in man['nodes'].values():
    pc = norm(n['key']['pc24']); allpc.add(pc)
    for d in n.get('demands', []):
        t = d.get('target')
        if t and t.get('pc24') is not None and 'call' in d.get('kind', ''):
            callers[norm(t['pc24'])].add(pc)
        elif 'indirect' in d.get('kind', '') or 'dispatch' in d.get('kind', ''):
            indirect.add(pc)
reach = set(sinks); work = list(sinks)
while work:
    c = work.pop()
    for p in callers[c]:
        if p not in reach: reach.add(p); work.append(p)
if '--check' in opt:
    for h in opt['--check'].split(','):
        h = int(h, 16); print(f'{h:06X}', 'YIELDS' if h in reach else ('?' if h in indirect else 'no') if h in allpc else 'absent')
elif '--only' in opt:
    for h in opt['--only'].split(','):
        h = int(h, 16)
        if h in reach: print(f'{h:06X}')
else:
    for pc in sorted(reach): print(f'{pc:06X}' + (' ?' if pc in indirect else ''))
