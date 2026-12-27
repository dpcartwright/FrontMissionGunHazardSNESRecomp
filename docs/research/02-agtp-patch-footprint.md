# 02 — Aeon Genesis v1.01 patch footprint (2026-12-23)

Question: where does `ghazard.ips` (SHA-256 `5ac1c388…60bd2`) write, and what does that mean for
generation? Computed from the IPS records alone (record offsets − 512 for the copier header; HiROM
file offset `0xNNxxxx` = `$(C0+NN):xxxx`). Nothing here needs or contains ROM bytes. Which writes are
code and which are data is **[UNVERIFIED]** until the dump is disassembled.

## Totals
- 925 records (11 RLE), 157,261 bytes written. No truncate extension.
- Highest write ends at bare offset `0x2FF200`: the image stays 3 MiB, with no expansion.
- Two records hit the 512-byte copier header (offsets 4 and 8). They are irrelevant: intake
  strips the header after patching.
- No writes to the internal header or vectors (`$C0:FFB0-FFFF`).

## By bank
| bank | bytes | shape | likely role [UNVERIFIED] |
|---|---|---|---|
| `$C5` | 62,984 | 4 large runs from `$C5:0001` | English script (replaces the JP script) |
| `$C6` | 63,593 | 4 runs from `$C6:0001`, almost the whole bank | English script |
| `$E9` | 21,559 | `$E9:0126` (4,005), `$E9:30DF` (14,841) | font / text graphics |
| `$C7` | 4,745 | many patches from `$C7:02D7`, a 3,480-byte run at `$C7:8AEC` | menus and tables; possibly code |
| `$E6` | 1,722 | `$E6:001B`…`$E6:187B` | graphics or tables |
| `$EF` | 1,398 | runs starting on `$x00`/`$x80` boundaries in `$EF:E800-F1FF` | **new code in free space** (shape of added routines: the readme's text compression) |
| `$E8` | 701 | `$E8:76CF` (740) | data |
| `$C0`-`$C4` | 554 | ~140 writes of 1-4 bytes (a few up to 74) | **hooks and operand edits in game code**: `$C0:20F5`, `$C0:AFFF`, `$C0:BC36`, `$C0:D31E`, `$C1:20FC`, `$C2:A9AB`/`$AA33`, `$C3:618C`, and a dense cluster in `$C4:594C-6D20` |

## What it means for generation
- Code changes are small and scattered: 1-2-byte edits in banks `$C0`-`$C4` (immediate operands,
  branch targets, `JSL` targets) plus a few kilobytes of new code, probably in `$EF`. Like Valken's
  AGTP hooks (`$80:FE60`/`$9F:A000`), the new routines need roots in the cfg. Expect JSL hooks from
  the `$C0`-`$C4` edits into `$EF`.
- The script banks (`$C5`/`$C6`) are data, but the readme says the script embeds 65816 code. Some
  of it may run from ROM in these banks, or be copied to WRAM. Coverage capture on the target, not
  on the JP image, has to find those roots.
- The dense `$C4:594C-6D20` cluster (about 40 tiny writes) looks like a text-rendering routine
  retuned for the English font (widths, tile counts). It is a candidate for the "dropped letter"
  known issue [UNVERIFIED].
- Gating against the unpatched JP image (for the TAS) and the patched target (for everything else)
  covers different code in these places. The cfg must not assume the JP bytes there.
