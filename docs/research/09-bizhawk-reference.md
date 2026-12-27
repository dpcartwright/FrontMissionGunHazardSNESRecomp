# 09 — Can an emulator give reference RAM for the 51,874 desync?

Question: the re-timed TAS stops matching the encode at 51,874 because the game's state has drifted
([04](04-rng-at-the-wall.md), [2026-12-23-tas-sync](../status/2026-12-23-tas-sync.md)). No WRAM
from a good run exists, only the video encode. If an emulator replays movie 3180M as BizHawk 1.11.6
did, its WRAM at the wall is the target the brute force lacked. Which emulator can?

**Answer: BizHawk 1.11.6 itself, headless under Wine. Its WRAM showed what the wall really is.**
- **The wall is two counters, not RNG.** The re-timing's inserted frames advanced the gameplay
  timer `$7E:1BA7` (+21) and the total-frame counter `$7E:0048` (+46).
- **Corrected, the TAS plays through.** With both reset to the reference values at the wall
  stage's start, and the last re-timing nudge dropped, the port matches the reference byte for byte
  from 51,200 to 60,000. That covers the wall, the stage clear and two more stages.
- **BizHawk 2.9.1 is out.** Its v87 core does not keep 1.11.6's timing.

## BizHawk 1.11.6 on Windows
- Installed in `C:\bh116` (release zip sha256 4eecb4b0…652ca9). The runtimes it needs
  are present: .NET 4.8.1 and x86 VC++ 2010/2015.
- It cannot start from the ssh session. `Program.SubMain` always creates an OpenTK GL window first,
  whatever the display method, and `OpenTK.NativeWindow` throws NullReferenceException with no
  display device in a non-interactive session.

## BizHawk 2.9.1 on Linux (Linux, Xvfb)
2.9.1 still has the bsnes v87 core: `LibsnesCore.cs`,
`[PortedCore(CoreNames.Bsnes, "byuu", "v87", …)]`, profile fixed to Compatibility. Tooling is in
`tools/oracle/bizhawk/`:
- `run.sh`: Xvfb; dismisses the "This EmuHawk is privileged" box, because WSL runs as root and `/`
  has mode 644 so other users cannot run anything; sound off; config pins SNES → BSNES.
- `dump.lua`: WRAM records.
- `bh_cmp.py`: compares against gh-verify dumps.

It plays the 455,271-frame movie at about 160 fps.

### Findings
1. **Pin the core.** Without `PreferredCores.SNES = BSNES` the movie ran on another core (the log
   mounts `snes9x.wbx` first). An earlier sweep of input shifts was meaningless for that reason.
2. **The intro-skip Start (movie frame 513) needs a +2 shift.** With the core pinned:
   - a 1-frame Start lands from frame 515 on, and is not seen at 510–514;
   - a 3-frame press from 513 works;
   - `shift_bk2.py … 2` makes the skip land: `$7E:0046` freezes at `$49`, as in the port's run.
3. **The offset grows: 2.9.1 gains lag frames 1.11.6 did not.** Against the port's run of the
   unmodified movie (`sess/tas-orig`, which matches the encode frame for frame to 14,164):

   | frame | 2.9.1 vs port | differing bytes in low 8 KiB |
   |---|---|---|
   | 12 | in step | 0 |
   | 200–400 | 2 frames behind | 5–20 |
   | 600 | 3 frames behind | 28 |

   From about frame 640, after the next Start (582 → 584), it is lost: over 600 bytes differ at
   every offset within ±6. With the +2 shift its first stage starts at frame 5,352 (`$0E24`
   0 → 250), where the encode's starts at 976.
4. The bytes that differ while in step are task stacks and the scheduler slot (`$15BE`, `$1600–`,
   `$1DA6–`), plus `$006B/6C/6F`. That fits interrupt landing points, not game state.

So 2.9.1's port of v87 is not cycle-identical to 1.11.6's `libsneshawk-32-compatibility.dll`
[UNVERIFIED which change; BizHawk moved the core into its waterbox host in 2.x]. This port, not
2.9.1, follows 1.11.6 through the intro. As a reference for a lag-timing desync, 2.9.1 is out.

## BizHawk 1.11.6 under Wine (Linux): the reference
`tools/oracle/bizhawk/run116.sh` (setup / run), `dump116.lua` (Lua 5.1). Getting it to run took six
fixes, each a crash or a modal box:
1. Wine, because there is no display device in a Windows ssh session.
2. 32-bit Mesa GLX on Xvfb.
3. Wine's fonts, for `GenericSansSerif`.
4. `DispMethod` GdiPlus, because the D3D9 shaders do not compile under Wine.
5. Dummy sound, because DirectSound has no driver.
6. The Lua console and script auto-loaded from `config.ini`, because 1.11.6 has no `--lua` switch
   (`CommonToolSettings` / `RecentLua`).

It runs at about 58 fps with 8 KiB dumps every 4 frames.

### It is the movie as recorded
- **Frames 1–2,000:** in step with the port's run of the unmodified movie (`sess/tas-orig`) at
  offset 0, with 4–47 bytes of low WRAM differing (stacks).
- **Stage events:** stage starts match the encode-timed run (976, 8,252, 14,048, …). It goes on
  through the wall's stage (start 49,760, clear 52,592) and later stages to 60,000.
- **Where `tas-orig` leaves it:** `tas-orig` departs at about 14,204. The first slip is frame
  14,175: the task switch through `$15BE` (`$1601` → `$15EF`, `$0044` cleared) happens one frame
  later in the port. That is the port's timing, not input. The re-timing's +2 at 14,182 papered
  over it.

### The re-timed TAS against the reference
`sess/tas-rs` (the re-timed movie) follows the reference stage for stage, +24 frames from 16,372
and +46 from 21,623 on. Compared at exactly +46, with 2-frame dumps so the phases line up:
- **At the wall stage's start** (reference 49,800 / ours 49,846) only three bytes differ outside
  stacks:
  - `$0048` (total frames, +46);
  - `$1BA7` (gameplay timer: low byte `$C6` vs `$DB`, +21);
  - `$15EE` (stack).
- **The timer** runs ahead by half the frame offset all through (it ticks every 2 frames, also on
  some between-stage screens: the +24 at 21,509 lies between stages and still moved it).
- **Without correction,** objects differ from about 50,800, and 481 bytes differ by 51,200.
- **Timer corrected** (`GH_POKE_ADD=49808:1BA7:-21`): identical outside stacks through 51,400.
- **Timer and `$0048` corrected:** the first difference is at reference 51,476 / ours 51,522
  (`$0061`/`$0065`). That frame is the re-timing's 10th edit, "51,522 press moved +1", made while
  the run was already off the reference.
- **Corrections plus that edit dropped** (`extend_rs.py --seam 51480`): **0 differing bytes outside
  stacks at every 4-frame sample from 51,200 to 60,000** (the end of the first reference run), and
  the same stage clears.

The 2026-12-23 brute force ([2026-12-23-evening](../status/2026-12-23-evening.md), method D) poked
`$0046` and `$1BA7` by ±40 at 51,740. It lacked the target values, and it poked after the
divergence had begun at 50,800.

## v087ref: the same core, native (Linux)
`tools/oracle/v087/build.sh` builds BizHawk 1.11.6's own `libsnes` (bsnes v087, profile
compatibility) from the 1.11.6 tag (commit `de576bb0`) as a Linux static library.
`tools/oracle/v087/driver.cpp` plays the movie's `Input Log.txt` on it and writes the same
records as `dump116.lua`.
- **What the build needed:**
  - the Windows IPC wrapper left out, plus stubs for `pwrap_init` and `cdlInfo`;
  - the standard C++ headers pre-included, because 2012-era nall code opens namespaces over them.
- **Two host steps of BizHawk's `LibsnesCore.cs` are part of the timing:**
  - a second `power` after the cartridge load;
  - in deterministic mode (always on for this profile), a core serialisation at load and before
    every frame. Serialising runs bsnes's threads to their save points (`system.runtosave`).
  - Without these, WRAM leaves 1.11.6's from frame 68. With them, the records are **byte-identical
    to BizHawk 1.11.6 under Wine on all 15,000 samples from 0 to 60,000**.
- **Speed:** about 270 frames a second, 455,271 frames in about 28 minutes, against 58 fps under
  Wine.
- **Tracing:** `V087_TRACE=F0:F1 V087_TRACE_OUT=P` writes `frame pc V H` for every instruction in
  frames F0–F1. The bsnes trace line's disassembly is dropped in the driver, so the file is
  addresses and beam positions.
- **Comparing traces:** `tools/oracle/v087/tracecmp.py` lines it up with the port's interpreter
  trace (`SNESRECOMP_INTERP_CTRACE`, seed build) and reports clock differences per PC.
- **gh-verify output to compare against:** gh-verify can write the same records
  (`GH_DUMP_REC`, `GH_DUMP_REC_EVERY/PHASE/LEN`), and `tools/oracle/bh_bh_cmp.py` compares two
  record files at an offset.

### What is committed
- `corpus/inputs/tas3180m-recomp2.script.txt` and `.json` (provenance, corrections, evidence).
- The corrections travel in the session: `meta.json` `"poke_add"`, applied by gh-verify through the
  runtime's `GH_POKE_ADD` (`tools/script_to_session.py --poke-add`).
- Gate `sess/tas-rs3` (60,000 frames): checks written by the interpreter-only build, compiled build
  1000/1000, hash `9135845f17704108`.
- It is a gate session with two documented WRAM writes, not a pure-input movie. Pure input cannot
  take back frames the port spends that bsnes v087 did not.

## Beyond 60,000: two port differences found with v087ref
A full-movie v087ref reference (every 4th frame, 455,271 frames) against full-length replays,
compared with `bh_bh_cmp.py --mask-stacks --ignore 15BE-15BF`:

### 1. Opposite directions (fixed: patch 0013)
- **The finding:** the corrected session matched to reference 61,468 and diverged at 61,469.
  - The movie holds Left+Right there.
  - The pad bytes `$0062`/`$0066` read `03`/`02` in the reference and `00` in the port.
  - The runtime's `RtlRunFrame` cancels Left+Right and Up+Down (`external/snesrecomp/runner/src/common_rtl.c`).
  - BizHawk 1.11.6 passes them to the game.
- **How often the movie does it:** 10 frames, at 10,855, 10,954, 39,066, 61,469, 69,890,
  240,451, 256,005, 260,622, 343,807 and 447,205 (counted from the movie's input log).
- **The fix:** `patches/snesrecomp/0013-allow-opposing-directions.patch` adds
  `SNESRECOMP_ALLOW_OPPOSING=1`.
  - gh-verify sets it for a session whose meta.json has `"allow_opposing": "1"`
    (`tools/script_to_session.py --allow-opposing`).
  - Sessions recorded in the page keep the cancelling, because the page's core cancels.
- **Result:** the corrected session then matches the reference to 72,780.
  - The only other differences are four single samples in transient bytes (`$0044`,
    `$0000`/`$0001`, `$0008`, `$000A`).
  - At 72,811 the reference counts a frame the port spends as a lag frame (`$0046`).

### 2. HDMA overhead (the port's timing drift)
- **Instruction costs agree.** Instruction traces at 14,119–14,121, port seed build against
  v087ref, were run through `tools/oracle/v087/costdiff.py`. Over 36,426 matched instructions the
  per-instruction costs agree (net −124 clocks). The NMI handler and the V5 IRQ handler take the
  same time.
- **The loop progress drifts.** The port's main-task copy loop falls about 0.5 steps a frame behind
  the reference from 14,104. By 14,166 it is 30 steps behind, and the 14,175 task switch lands a
  frame late.
- **The HDMA charges differ.** The port charges HDMA a flat 18 clocks of per-line overhead
  (`runner/src/snes/dma.c`).
  - bsnes v087 (`snes/cpu/dma/dma.cpp`, `timing/timing.cpp` in the 1.11.6 source) charges: a wait
    for the 8-clock DMA phase (`8 - dma_counter()`, 1–8 clocks), 8 clocks of setup, the channel
    work, then a wait to the end of the CPU's current cycle.
  - In the traces the port's per-line charge is a constant 58 here. v087's varies from 54 to 66.
- **The experiment.** `SNESRECOMP_HDMA_V087=1` (with `SNESRECOMP_HDMA_PHASE`,
  `SNESRECOMP_HDMA_SYNC`) uses v087's form, with the clock at the H=1104 edge.
  `tools/oracle/knob_sweep.sh` scores each setting by the loop lead and the task-switch frame
  against the reference.

| setting | lead at 14,166 | task switch (reference 14,175) |
|---|---|---|
| default (flat 18) | +30 | 14,176 |
| v087 form, sync 6, phase 0 | +27 | 14,176 |
| v087 form, sync 6, phase 6 | 0 | 14,175 |
| v087 form, sync 6, phase 2 | +9 | 14,175 |
| v087 form, no sync | −12 | 14,175 |

- **The unmodified movie with it.** With phase 6 (and opposite directions allowed), the
  unmodified movie matches the reference to 18,244. This is without the re-timing's +2 at 14,182
  and +24 at 16,347, which are no longer needed.
- **Where it goes next.** At 18,249, a scene change, the port takes a frame's step one frame later.
  After that only `$0048` differs until 18,270, and more from 18,324.
  - The traces there differ by a few dozen clocks net.
  - Matching exactly would need v087's HDMA start at the CPU cycle edge after H=1104, and its
    sync to that cycle's length, which the beam walk does not know. [UNVERIFIED that this is the
    remaining cause]
- **Off by default.** The port's default stays the flat 18 (calibrated on MesenCE, closer to
  hardware than v087). The v087 form is a gating option, not a fidelity fix.

## Open
- **Re-timing beyond 72,780.** The corrected session needs a further correction at 72,811 (a
  lag-frame difference).
- **An exact v087 timing mode.** HDMA cycle-edge alignment and sync, then anything that remains,
  so the unmodified movie plays with no corrections at all.
