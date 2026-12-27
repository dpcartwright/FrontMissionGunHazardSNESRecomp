#!/usr/bin/env python3
"""Interrupt handler durations in a v087ref trace and a port interpreter trace.

    irqdur.py V087_TRACE PORT_TRACE [--vectors FF3E,FF42]

For each entry at a vector stub PC: the interrupted PC is the instruction that would have run next
(taken as the PC logged after the handler, the first return to an address that is not part of the
handler's run). Duration = clock at that return - clock at entry. Prints both lists side by side
in order. Addresses and clock counts only.
"""
import re, sys, collections
vecs = {0xFF3E, 0xFF42}
if "--vectors" in sys.argv:
    vecs = {int(x, 16) for x in sys.argv[sys.argv.index("--vectors") + 1].split(",")}
def load_v(path):
    out = []; wrap = 0; last = None
    for line in open(path):
        f, pc, vv, hh = line.split(); vv, hh = int(vv), int(hh)
        if last is not None and vv < last - 100: wrap += 262 * 1364
        last = vv; out.append((int(pc, 16), wrap + vv * 1364 + hh, vv, hh))
    return out
def load_p(path):
    rx = re.compile(r"pc=([0-9A-Fa-f]+) op=[0-9A-Fa-f]+ mc=(\d+)"); out = []
    for line in open(path):
        m = rx.search(line)
        if m:
            e = (int(m.group(1), 16), int(m.group(2)), -1, -1)
            if out and out[-1][:2] == e[:2]: continue
            out.append(e)
    return out
def durations(T):
    res = []
    for k in range(1, len(T)):
        if T[k][0] in vecs and T[k - 1][0] not in vecs:
            # the interrupted instruction is the one that follows T[k-1] in normal flow: find the
            # first later k2 whose PC equals the PC that ran next after the same T[k-1] elsewhere,
            # approximated as: the first return to a PC within 4 bytes after T[k-1]'s PC, same bank
            prev = T[k - 1][0]
            for k2 in range(k + 1, min(len(T), k + 20000)):
                pc = T[k2][0]
                if pc >> 16 == prev >> 16 and 0 < (pc - prev) <= 4 or pc == prev:
                    res.append((T[k][0], T[k][1], T[k2][1] - T[k][1], k2 - k, T[k][2], T[k][3])); break
    return res
dv = durations(load_v(sys.argv[1])); dp = durations(load_p(sys.argv[2]))
print("v087: vector V H duration(clk) instrs   |   port: vector duration instrs")
for k in range(max(len(dv), len(dp))):
    l = f"{dv[k][0]:04X} V{dv[k][4]:3d} H{dv[k][5]:4d} {dv[k][2]:7d} {dv[k][3]:5d}" if k < len(dv) else " " * 34
    r = f"{dp[k][0]:04X} {dp[k][2]:7d} {dp[k][3]:5d}" if k < len(dp) else ""
    print(l, "  |  ", r)
