# tools/oracle/

The reference-emulator harness and the diagnostics used when a gate fails. Run
everything from the repository root; scratch output goes to
`${RECOMP_WORK:-.work}`.

| Group | Files |
|---|---|
| Gates | `gate_both.sh` (regenerate + gate one or both editions), `fullgate.sh` (whole-movie differential), `quick_dt.sh` |
| Reference emulator | `v087/` (native BizHawk 1.11.6 libsnes + `driver.cpp`), `bizhawk/` (BizHawk under Wine or Xvfb, Lua dump scripts) |
| Re-timing | `v087_resync.py`, `extend_rs.py`, `resync_diag.py`, `rs_*.py`, `decode-ref.sh`, `videoalign.py` |
| Comparing runs | `bh_cmp.py`, `bh_bh_cmp.py`, `firstdiff.sh`, `framecmp.c`, `stackdiff.py`, `audiocmp.py`, `cycalign.py`, `v087/tracecmp.py`, `v087/costdiff.py` |
| Coverage | `entries_profile.py` (routine entries from v087ref), `exit_classify.py`, `lle_reasons.py`, `inline_skips.py`, `obj_handlers.py`, `capstrip.py` |
| Timing experiments | `hdma_sweep.sh`, `knob_sweep.sh`, `knob_probe.py` |

[../../TESTING.md](../../TESTING.md) explains which of these the gates use and
how to rebuild their inputs. Most of the rest are diagnostics written for one
investigation; their docstrings say what each was for.
