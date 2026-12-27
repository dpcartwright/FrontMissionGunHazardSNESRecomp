# ADR 0001 — Target: the JP [!] dump plus Aeon Genesis v1.01; develop and gate on JP

Status: **accepted** (2026-12-23). Owner: "Target needs to include the English translation yes. If
that presents a problem in terms of sourcing TAS files then is it possible to develop and test
against the japanese version and then apply english translation on top? Do whatever is most
optimal/feasible."

## Context
- *Front Mission: Gun Hazard* was released only in Japan. The one complete English translation is
  Aeon Genesis v1.01 (2004), an IPS that keeps the 3 MiB HiROM size
  (`docs/research/01-sources-and-prior-art.md`, `02-agtp-patch-footprint.md`).
- The only public input corpus, TASVideos 3180M, runs on the unpatched JP image.
- The patch changes code as well as data: hooks in `$C0`–`$C4` (dense at `$C4:594C`–`6D20`), new
  code at `$EF:E800`–`F1FF` (inside the 6,270-byte zero tail the JP image has in `$EF`), and
  65816 code embedded in the script (`$C5`/`$C6`, per the patch readme).

## Decision
Two images, one set of cfgs:

| image | file | role |
|---|---|---|
| JP `[!]` | `vanilla/gh-j.sfc` (SHA-1 `65da5aea…`) | development and gating: TAS 3180M replays on it in bsnes and in the JP build |
| JP + AGTP v1.01 | `vanilla/gh-agtp.sfc` (SHA-1 `765e5367…`) | the shipped program |

- Both come from `tools/rom_intake.py`: header stripped, the IPS applied to the headered image,
  then the internal checksum recomputed (`$FFDC`–`$FFDF`). The result is byte-identical to the
  owner's pre-patched copy (checked with `cmp`, 2026-12-23).
- Bank cfgs, names and runtime patches are written once. The AGTP generation adds only the roots
  the patch introduces (its `$EF` routines and hook targets) as an overlay cfg, so the JP cfg stays
  the source of truth.
- Code the patch does not touch is the same bytes in both images, so a routine that passes the TAS
  gate on JP compiles to the same C in the target. Routines the patch touches are gated by
  differential tests against the interpreter on the target, and by owner playthroughs.
- No ROM, patch or derived image is committed. The owner supplies the dump.

## Consequences
- The TAS gives full-game coverage for most code without needing an English movie.
- Text and font paths are tested mainly on the target (interpreter difftest, playthroughs).
- The readme's known issues (a green-screen lock near the end, dropped letters) belong to the
  patch, not the recompilation; reproduce them in the interpreter before anyone fixes them.
