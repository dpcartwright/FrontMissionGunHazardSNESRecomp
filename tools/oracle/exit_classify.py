#!/usr/bin/env python3
"""Classify callees whose exit widths block compilation (candidates for `exit_mx_at`).

  tools/oracle/exit_classify.py ROM CALLEES.json [--cfg]

CALLEES.json: [[PC24hex, "m0x0", blocked_count], ...] (from the analyzer manifest's
`unproven_call_at_*_to_*` reasons). Each callee is walked over every path from its entry
(branches followed, calls stepped over, widths tracked through REP/SEP; PLP makes them unknown)
up to 400 instructions, and is classified:
  plain      every path ends in RTS/RTL with known widths -> those widths (one set: declarable)
  handler    DEC/PHA/RTS or PHA/RTS at the end: a jump to a handler (Valken's declared kind)
  risky      stack switching (TCS/TXS), PEA/PHK/PHA followed by RTS/RTL (push-continuation
             trampoline), stack-relative stores, RTI, BRK/COP, JSL into the task scheduler
             ($C0:0537/$C0:0541) or indirect jumps: never declared
  unknown    widths lost (PLP) or the walk did not finish
--cfg prints `exit_mx_at` lines for the plain and handler callees. Handler ones are 0 0 plus
`force_lle` (the generator compiles their RTS as a tail jump: declared alone, C02431 and C14D96
broke the JP TAS; kept interpreted they run in a nested frame as in cybernator-recomp). The
handler is entered with the caller's 16-bit widths and the game's handlers return 16-bit; a
wrong width is handed back to the interpreter by the runtime guard).
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                "external", "snesrecomp"))
from recompiler import snes65816 as s  # noqa: E402
from recompiler.v2 import decoder as _dec  # noqa: E402
import snes65816 as _ds  # noqa: E402  the decoder's own instance (it imports top-level snes65816)

SCHED = {0xC00537, 0xC00541}


def walk(rom, pc24, m, x):
    seen, stack, exits, flags = set(), [(pc24, m, x, ())], set(), set()
    steps = 0
    while stack:
        pc, m, x, recent = stack.pop()
        while True:
            if (pc, m, x) in seen:
                break
            seen.add((pc, m, x))
            steps += 1
            if steps > 400:
                flags.add("long")
                return exits, flags
            bank, addr = pc >> 16, pc & 0xFFFF
            insn = s.decode_insn(rom, s.rom_offset(bank, addr), addr, bank, m, x)
            if not insn:
                flags.add("undecodable")
                break
            mn = insn.mnem
            recent = (recent + (mn,))[-4:]
            nxt = (bank << 16) | ((addr + insn.length) & 0xFFFF)
            if mn in ("TCS", "TXS", "RTI", "BRK", "COP", "STP", "WAI", "XCE"):
                flags.add("stack/" + mn)
            if insn.mode == 13 and mn.startswith("ST"):   # stack-relative store
                flags.add("stack-rel")
            if mn == "REP":
                m = 0 if insn.operand & 0x20 else m
                x = 0 if insn.operand & 0x10 else x
            elif mn == "SEP":
                m = 1 if insn.operand & 0x20 else m
                x = 1 if insn.operand & 0x10 else x
            elif mn == "PLP":
                m = x = None
                flags.add("plp")
            if mn in ("RTS", "RTL"):
                if "PEA" in recent[:-1] or "PHK" in recent[:-1] or "PER" in recent[:-1]:
                    flags.add("push-continuation")
                elif recent[-2:-1] == ("PHA",) or recent[-3:-1] == ("DEC", "PHA"):
                    flags.add("handler")
                elif "PHA" in recent[:-1] or "PHX" in recent[:-1] or "PHY" in recent[:-1]:
                    flags.add("push-ret")
                exits.add((mn, m, x))
                break
            if mn in ("JMP", "JML") and insn.mode not in (6, 9):
                flags.add("indirect-jump")
                break
            if mn in ("JSL",) and (insn.operand & 0xFFFFFF) in SCHED:
                flags.add("scheduler")
            # A direct call to a routine that consumes inline argument bytes returns past them
            # (the decoder's own detector, as the analyser uses): step over those bytes too.
            if (mn == "JSR" and insn.mode == 6) or (mn == "JSL" and insn.mode == 9):
                tgt = (bank << 16) | (insn.operand & 0xFFFF) if mn == "JSR" else insn.operand & 0xFFFFFF
                try:
                    skip = _dec.detect_inline_arg_bytes(rom, tgt >> 16, tgt & 0xFFFF,
                                                        1 if m is None else m, 1 if x is None else x)
                except Exception:
                    skip = None
                if skip:
                    nxt = (bank << 16) | ((addr + insn.length + skip) & 0xFFFF)
                    flags.add("inline-args")
            if mn in ("JMP",) and insn.mode == 6:
                pc = (bank << 16) | (insn.operand & 0xFFFF)
                continue
            if mn in ("JML",):
                pc = insn.operand & 0xFFFFFF
                continue
            if mn in ("BRA", "BRL"):
                pc = (bank << 16) | (insn.operand & 0xFFFF)
                continue
            if mn in ("BEQ", "BNE", "BCC", "BCS", "BPL", "BMI", "BVC", "BVS"):
                stack.append(((bank << 16) | (insn.operand & 0xFFFF), m, x, recent))
            pc = nxt
    return exits, flags


def main():
    rom = open(sys.argv[1], "rb").read()
    s.set_rom_mapping(s.ROM_MAP_HIROM)
    _ds.set_rom_mapping(_ds.ROM_MAP_HIROM)  # else detect_inline_arg_bytes reads LoROM offsets
    callees = json.load(open(sys.argv[2]))
    cfg = "--cfg" in sys.argv
    for t, mx, n in callees:
        pc = int(t, 16)
        if pc >> 16 in (0x7E, 0x7F):
            kind, why = "risky", "wram"
        else:
            try:
                exits, flags = walk(rom, pc, int(mx[1]), int(mx[3]))
            except (AssertionError, IndexError, KeyError, ValueError) as e:
                exits, flags = set(), {"undecodable"}  # the walk left ROM (data read as code)
            risky = flags & {"push-continuation", "scheduler", "indirect-jump", "stack-rel", "undecodable"} | \
                {f for f in flags if f.startswith("stack/")}
            widths = {(m, x) for _, m, x in exits}
            if risky:
                kind, why = "risky", ",".join(sorted(risky))
            elif "handler" in flags:
                kind, why = "handler", f"exits {sorted(exits, key=str)}"
            elif exits and len(widths) == 1 and None not in next(iter(widths)) and "long" not in flags:
                kind, why = "plain", f"exits {sorted(exits)}"
            else:
                kind, why = "unknown", f"{sorted(flags)} exits {sorted(exits, key=str)}"
        if cfg:
            if kind == "plain":
                m, x = next(iter({(m, x) for _, m, x in walk(rom, pc, int(mx[1]), int(mx[3]))[0]}))
                print(f"exit_mx_at {t} {m} {x}   # plain: every path returns with these widths (blocks {n})")
            elif kind == "handler":
                print(f"exit_mx_at {t} 0 0   # handler jump (DEC/PHA/RTS): returns as the 16-bit handler does (blocks {n})")
                print(f"force_lle {t}")
        else:
            print(f"{t} {mx} blocks {n:3d} {kind:8s} {why}")


if __name__ == "__main__":
    main()
