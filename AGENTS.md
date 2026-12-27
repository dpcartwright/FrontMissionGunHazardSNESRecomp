# Rules for contributors and AI assistants

1. Never commit a ROM, a ROM patch, generated C, a savestate, a save file, an
   input movie, a recorded session, a screenshot of the game, or a byte dump of
   the cartridge. Run `python3 tools/check-public.py --git` before every commit.
2. Never paste disassembly or generated C into an issue, a pull request or a
   chat with a hosted model. Addresses, register names and mnemonic names are
   fine; the code bytes are not.
3. Scripts find the repository root from their own path and keep scratch files
   under `${RECOMP_WORK:-.work}`. No absolute paths, no host names.
4. A change to the framework is a numbered patch in `patches/<framework>/` with
   a header that states the problem, the change, the measurement and the
   environment lever that turns it off. Only gated patches go in that
   directory: every consumer applies all of them.
5. A change is done when the gates in TESTING.md pass on both editions and the
   expected-results table still matches. Say which gates you ran.

## This repository

- Develop and gate on the Japanese edition; the English edition is built from the
  same configuration plus `port/recomp/` overlays for the patch's own code.
- The gates are in [TESTING.md](TESTING.md). A change to `port/recomp*/` or to a
  runtime patch is done when `tools/oracle/gate_both.sh both` passes and both full
  gates still print the hashes in TESTING.md §6.
- Routines that pull their return address and return elsewhere (handler jumps)
  must be declared with an explicit exit and kept in the interpreter
  (`exit_mx_at` + `force_lle`); a stack-balance walk finds them.
