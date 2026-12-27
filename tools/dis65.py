#!/usr/bin/env python3
"""Linear 65816 disassembly of a HiROM image (Gun Hazard), using the pinned framework's decoder.

  dis65.py <rom.sfc> <BB:AAAA> [count=40] [--m 0|1] [--x 0|1]

Tracks REP/SEP for the M/X widths (linear only: a branch target's widths may differ).
Output stays local - ROM-derived listings never go to cloud lanes (AGENTS.md).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "external", "snesrecomp"))
from recompiler import snes65816 as s  # noqa: E402


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    rom = open(a[0], "rb").read()
    bank, pc = (int(v, 16) for v in a[1].split(":"))
    count = int(a[2]) if len(a) > 2 and not a[2].startswith("--") else 40
    m = int(a[a.index("--m") + 1]) if "--m" in a else 1
    x = int(a[a.index("--x") + 1]) if "--x" in a else 1
    s.set_rom_mapping(s.ROM_MAP_HIROM)
    for _ in range(count):
        off = s.rom_offset(bank, pc)
        insn = s.decode_insn(rom, off, pc, bank, m, x)
        raw = rom[off:off + (insn.length if insn else 1)].hex(" ")
        if not insn:
            print(f"{bank:02X}:{pc:04X}  {raw:<12} ???")
            pc += 1
            continue
        opnd = f"${insn.operand:0{6 if insn.mode in (s.LONG, s.LONG_X) else 4}X}" if insn.length > 1 else ""
        print(f"{bank:02X}:{pc:04X}  {raw:<12} {insn.mnem:<4} {opnd:<8} ; m={m} x={x} mode={insn.mode}")
        if insn.mnem == "REP":
            m = 0 if insn.operand & 0x20 else m
            x = 0 if insn.operand & 0x10 else x
        elif insn.mnem == "SEP":
            m = 1 if insn.operand & 0x20 else m
            x = 1 if insn.operand & 0x10 else x
        pc = (pc + insn.length) & 0xFFFF


if __name__ == "__main__":
    main()
