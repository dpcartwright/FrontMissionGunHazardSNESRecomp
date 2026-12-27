# Testing

The port is tested by **differential replay**: the same input is replayed by two
builds of the same game and every checkpoint hash must agree. The reference
build runs every routine in the framework's 65816 interpreter; the build under
test runs the compiled C. A compiled routine that disagrees with the interpreter
anywhere shows up as a checkpoint mismatch at the frame it first matters.

A second, independent check keeps the interpreter honest: a native build of the
emulator core the TAS was recorded on, used to re-time the TAS for this port and
to find timing differences in the runtime.

Everything below rebuilds from public inputs and your own cartridge.

## 1. What the gates prove

| Gate | Input | Proves |
|---|---|---|
| **TAS gates** (`tas-orig`, `tas-rs3`, `tas-rs4`) | The TAS, unchanged and re-timed, to 60,000 and 72,700 frames | The compiled build reproduces the interpreter on a long, fixed, demanding run that clears real stages |
| **Difftests** (14 per edition) | 7 points along the re-timed TAS × 2 seeds, then 15,000 frames of seeded random play (`tools/mksyn.py`) | Input nobody recorded: menus, deaths, odd paths. Catches routines the TAS never reaches |
| **Full gate** (`fullgate.sh`) | The whole 455,317-frame TAS on each edition | Compiled and interpreted agree to the end of the game, 7,588 checkpoints |
| **Parity** (`build-web.sh`, `build-windows.sh`) | 3,000 frames | The wasm and Windows builds compute the same machine as the native build |

Personal play sessions were also used as gates during development. They are not
published; record your own (§3) if you want more.

## 2. Reference emulator

The TAS was recorded on BizHawk 1.11.6 with its bsnes v087 core (`LibsnesCore`,
compatibility profile). Two ways to run that core are provided:

- **v087ref (native, recommended):** `tools/oracle/v087/build.sh` fetches
  BizHawk's `libsnes` at tag 1.11.6 (commit `de576bb067730f7c9328b6fdb4473acf3a30d2ec`,
  GPL), builds it as a Linux static library and links
  `tools/oracle/v087/driver.cpp`, which plays a movie's input log and writes
  low-WRAM records. It reproduces two host steps of BizHawk's `LibsnesCore.cs` that
  affect timing: a second power-on after load, and a core serialisation before every
  frame. With both it is byte-identical to BizHawk 1.11.6 over the first 60,000
  frames, and runs at about 270 frames a second.
- **BizHawk 1.11.6 under Wine:** `tools/oracle/bizhawk/run116.sh setup`
  downloads and checks the release zip and wine-mono, then `run116.sh run …`
  plays a movie with `dump116.lua`. Slower; kept to confirm v087ref.

Build v087ref in a sandbox (a VM or a WSL instance): it is third-party code from
2012. `RECOMP_WORK` (default `.work/`) holds its source and outputs.

The details, including what differs between v087 and the port's runtime and how
each difference was handled, are in
[docs/research/09-bizhawk-reference.md](docs/research/09-bizhawk-reference.md).

## 3. Inputs

| Input | Source | File | SHA-256 |
|---|---|---|---|
| TAS | [TASVideos publication 3180M](https://tasvideos.org/3180M) by hetfield90 | `hetfield90-frontmissiongunhazard.bk2` | `2e0ca614adb256264edbacbe82c16050a5d81706c2e3423604769bc6a91e17ac` |
| Re-timing edits | this repository | `corpus/inputs/tas3180m-recomp.edits.json` | (tracked) |
| Extension and state corrections | this repository | `corpus/inputs/tas3180m-recomp2.json` | (tracked) |

Download the movie from TASVideos and put it at
`corpus/movies/3180M/hetfield90-frontmissiongunhazard.bk2` (ignored by git).

**Your own sessions:** the browser build records every session under
`sessions/<id>/` (`inputs.bin`, `meta.json`, `checks.txt`), and `gh-verify`
replays a session or a chain of them from power-on, checking every hash. A
session you record is a gate for your own changes.

## 4. Converting inputs

The port does not lag on exactly the same frames as bsnes v087, so the movie's
inputs are re-timed for it. The edit lists in `corpus/inputs/` record that work;
these three commands rebuild the scripts from the movie, and each output must
match its hash:

```sh
mkdir -p corpus/inputs
python3 tools/bk2_to_input.py convert corpus/movies/3180M/hetfield90-frontmissiongunhazard.bk2 \
    corpus/inputs/tas3180m.script.txt --script
#   sha256 24f468280e4bc271f4d6115ae3378bfc08d46a59789a7c08ec09fbb0ccf788b4  (455,271 frames)

python3 tools/apply_edits.py corpus/inputs/tas3180m.script.txt \
    corpus/inputs/tas3180m-recomp.edits.json corpus/inputs/tas3180m-recomp.script.txt \
    --sha256 507d7191424dbbda537970e9068bf8d0138ae6a0b95620ccfdfcce2d8513277f

python3 tools/oracle/extend_rs.py corpus/inputs/tas3180m-recomp2.script.txt --seam 51480
#   sha256 633eb116898dfd56293f981507dbe3dae245e274e3e5ee6a06e1cd068986c1f3
```

(`apply_edits.py` needs numpy.) What the edits are: nine hold-frame insertions,
deletions and press moves up to frame 51,480 (net +46 frames), after which the
movie continues unchanged 46 frames later. Two counters the inserted frames
advanced, the gameplay timer `$7E:1BA7` and the frame counter `$7E:0048`, are
corrected once at frame 49,808 (`poke_add`), and the movie's ten frames that hold
Left+Right or Up+Down are passed to the game as BizHawk does
(`allow_opposing`, runtime patch 0013). Both corrections travel in the session's
`meta.json`; `gh-verify` applies them. These are gate sessions, not movies for
the play page.

Then make the sessions:

```sh
P='49808:1BA7:-21,49808:48:-46'
python3 tools/script_to_session.py corpus/inputs/tas3180m.script.txt        sess/tas-orig --frames 60000
python3 tools/script_to_session.py corpus/inputs/tas3180m-recomp2.script.txt sess/tas-rs3  --frames 60000  --poke-add "$P"
python3 tools/script_to_session.py corpus/inputs/tas3180m-recomp2.script.txt sess/tas-rs4  --frames 72700  --poke-add "$P" --allow-opposing
python3 tools/script_to_session.py corpus/inputs/tas3180m-recomp2.script.txt sess/tas-full-op --frames 455317 --poke-add "$P" --allow-opposing
python3 tools/script_to_session.py corpus/inputs/tas3180m-recomp.script.txt  sess/tas-rs   --frames 51500
```

`sess/tas-rs` is the prefix the difftests start from.

**Re-timing from scratch** (only needed after a runtime timing change):
`tools/oracle/v087_resync.py` re-times against v087ref slip by slip, and
`tools/resync.py` against the TASVideos encode (decoded by
`tools/oracle/decode-ref.sh`). Both write a new edit list; neither edits
`corpus/` itself.

## 5. Running the gates

Build the two verifiers per edition (after BUILDING.md §2–4):

```sh
# compiled build under test
cmake -S web -B web/build-native-jp -DCMAKE_BUILD_TYPE=Release -DGH_EDITION=jp && cmake --build web/build-native-jp -j
cmake -S web -B web/build-native    -DCMAKE_BUILD_TYPE=Release -DGH_EDITION=agtp && cmake --build web/build-native -j
# interpreter-only reference: vectors only, no coverage profiles
(cd port && tools/regen.sh --cfg-dir recomp-jp --rom ../vanilla/gh-j.sfc --no-default-profiles --out-dir src/gen-seed-jp)
(cd port && tools/regen.sh --rom ../vanilla/gh-agtp.sfc --no-default-profiles --out-dir src/gen-seed)
cmake -S web -B web/build-seed-jp -DCMAKE_BUILD_TYPE=Release -DGH_EDITION=jp   -DGH_GEN_DIR_OVERRIDE="$PWD/port/src/gen-seed-jp" && cmake --build web/build-seed-jp -j
cmake -S web -B web/build-seed    -DCMAKE_BUILD_TYPE=Release -DGH_EDITION=agtp -DGH_GEN_DIR_OVERRIDE="$PWD/port/src/gen-seed"    && cmake --build web/build-seed -j
```

Write each TAS session's checks with the reference build, once:

```sh
for s in tas-orig tas-rs3 tas-rs4; do
  : > sess/$s/checks.txt
  GH_WRITE_CHECKS=sess/$s/checks.tmp web/build-seed-jp/gh-verify vanilla/gh-j.sfc sess/$s && mv sess/$s/checks.tmp sess/$s/checks.txt
done
```

Then:

| Gate | Command | Passing output |
|---|---|---|
| TAS gates | `web/build-native-jp/gh-verify vanilla/gh-j.sfc sess/tas-rs4` (and `tas-orig`, `tas-rs3`) | `… 0 mismatched … hash <expected>` |
| Difftests | `tools/difftest-batch.sh` (both editions, 5 at a time) | every line `0 mismatched` |
| JP regenerate + gates | `tools/oracle/gate_both.sh jp` | `JP OK` |
| Full gate | `tools/oracle/fullgate.sh jp` and `tools/oracle/fullgate.sh agtp` | `7588 checkpoints compared, 0 mismatched … hash <expected>` |
| Parity | `tools/build-web.sh`, `tools/build-windows.sh` | `OK` lines |

`gate_both.sh` regenerates an edition, rebuilds it, runs its gates and restores
the previous generated tree if anything fails. Its AGTP half also replays the
development play sessions, which are not published: drop those two lines or
replace them with sessions of your own.

The full gate writes its checks with the interpreter build the first time
(`sess/tas-full-ck[-agtp]`), which takes as long as the compiled replay several
times over; delete that directory after a runtime change to rewrite them.

Scratch output goes to `${RECOMP_WORK:-.work}`. Allow a few GB for the full gate
and v087ref records.

## 6. Expected results

At the published state (framework branch in `external.pins` plus patches
0001–0020):

| Gate | Edition | Frames | Checkpoints | Final hash |
|---|---|---|---|---|
| `tas-orig` | JP | 60,000 | 1,000 | `4274ab180628ad5b` |
| `tas-rs3` | JP | 60,000 | 1,000 | `9135845f17704108` |
| `tas-rs4` | JP | 72,700 | 1,211 | `580917b8827c46a2` |
| full gate | JP | 455,317 | 7,588 | `061bf756f3af8aa2` |
| full gate | English | 455,317 | 7,588 | `72d4bc0c9813911f` |
| difftests | JP, English | 14 × 15,000 after each prefix | all | (seed-dependent; `0 mismatched`) |

These are the results of the development tree at the same configuration. A
rehearsal from a clean clone of this repository is the release gate; until it is
recorded here, treat a mismatch as a possible documentation error and report it.

## 7. When a gate fails

| Tool | Use |
|---|---|
| `tools/oracle/firstdiff.sh`, `tools/oracle/bh_cmp.py`, `bh_bh_cmp.py` | First differing frame and bytes between two record files (`GH_DUMP_REC`) |
| `tools/oracle/stackdiff.py` | Stack contents at a divergence, compiled against interpreted |
| `tools/bisect_lle.py` | Bisect which compiled routines break a session, by forcing groups back to the interpreter |
| `tools/oracle/lle_reasons.py`, `exit_classify.py` | Why a routine is interpreted, and what kind of exit it has |
| `tools/oracle/v087/tracecmp.py`, `costdiff.py` | Per-instruction clock comparison of the port's interpreter trace (`SNESRECOMP_INTERP_CTRACE`) with v087ref (`V087_TRACE`) |
| Runtime levers | Every runtime patch has an environment lever (`SNESRECOMP_…=0`) named in its header; turning one off is the quickest test of whether it is involved |

A worked example: an indirect-dispatch table added for bank C1 broke `tas-orig`
at frame 1,044. A stack-balance walk over the handlers showed one that pulls
three bytes before its return, so it returns to its caller's caller; it was
declared with an explicit exit and kept in the interpreter, and the gate passed.
