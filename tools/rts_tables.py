#!/usr/bin/env python3
"""Seed the handlers of RTS-dispatch jump tables as compiled roots.

  tools/rts_tables.py ROM IDENTITY_PROFILE OUT

Some dispatchers push a continuation and a table word and RTS into the handler (PEA ret; PHA; RTS),
so the handler is entered by RTS: no capture records a call and the handler stays interpreted.
TABLES lists such dispatchers, read from the disassembly, with the table's bank, address and
entry count and the widths at the RTS. Each word + 1 becomes one call discovery at the RTS.
THREADED lists threaded-code interpreters and other RTS-entered handler sets: each handler ends LDA next; DEC; PHA; RTS, so every
handler is entered by RTS; their addresses are the ones the game's code loads as immediates
(LDA #handler) into the command list. Differential tests gate the result.
"""
import json
import sys

# (RTS pc24, table pc24, entries, entry widths, note)
TABLES = (
    (0xE96FBD, 0xE96FC0, 7, "M0X0", "$E9:6FA2 decompressor: AND #$0F, ASL, LDA $E96FC0,X; PEA $6FBD; "
                                    "PHA; RTS. Seven words, $6FCE is code."),
)

# (RTS pc24 of the first dispatch, entry widths, handlers, note)
THREADED = (
    (0xC3017D, "M0X0", (0x017E, 0x01AC, 0x01E7, 0x021A, 0x024B, 0x02B9, 0x02F4, 0x0327, 0x035B, 0x0399,
                        0x048E, 0x05FD, 0x068A, 0x07AB, 0x07C4, 0x0814, 0x0868, 0x08B6, 0x093E,
                        0x009C, 0x48A1, 0x73C6),
     "$C3:0151 DMA command list: the list ($7E:212C,X) holds the handler addresses; each handler "
     "ends LDA $7E212C,X; DEC; PHA; RTS. $017E (PLD/PLB/PLP/RTL) ends the list. "
     "$009C/$48A1/$73C6 follow the same LDA $7E212C,X; DEC; PHA; RTS tail elsewhere in the bank and ran "
     "on the TAS."),
    (0xC475FB, "M0X0", (0x7601, 0x7611, 0x7656, 0x7662, 0x76E2, 0x7801),
     "$C4:75F9 script commands: INC; PHA; RTS into a record (a header word, then the handler, "
     "which ends in RTS). Records start after an RTS; these six ran on the TAS."),
)


def row(rows, site, target, mx, reason):
    rows.append({"bail_hits": 0, "completed_hits": 0, "emulation": 0, "entry_mx": mx,
                 "fallback_reason": reason, "first_frame": 0, "last_frame": 0,
                 "observed_hits": 1, "pending_hits": 0, "sequence": 920000000 + len(rows),
                 "site_kind": "call_gap", "site_pc24": "0x%06X" % site, "target_pc24": "0x%06X" % target,
                 "yielded_hits": 0})


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    rom = open(sys.argv[1], "rb").read()
    ident = json.load(open(sys.argv[2]))
    rows = []
    for site, table, n, mx, _ in TABLES:
        off = ((table >> 16) - 0xC0) << 16 | table & 0xFFFF
        for i in range(n):
            w = rom[off + 2 * i] | rom[off + 2 * i + 1] << 8
            row(rows, site, table & 0xFF0000 | (w + 1) & 0xFFFF, mx, "rts_table")
    for site, mx, handlers, _ in THREADED:
        for h in handlers:
            row(rows, site, site & 0xFF0000 | h, mx, "threaded_handler")
    out = {k: ident[k] for k in ident if k not in ("discoveries", "costs", "ram_routines")}
    out.update(discoveries=rows, costs=[], ram_routines=[])
    json.dump(out, open(sys.argv[3], "w"), indent=1)
    print(f"{len(rows)} RTS-entered handlers -> {sys.argv[3]}")


if __name__ == "__main__":
    main()
