# FrontMissionGunHazardSNESRecomp

A static recompilation of *Front Mission: Gun Hazard* (Square, Super Famicom,
1996, Japan only) to C, built as a native program, a Windows executable and a
browser (wasm) build. It runs the Japanese cartridge, or the Japanese cartridge
with Aeon Genesis's English translation patch applied.

It is built on [snesrecomp](https://github.com/RetroPortingToolKit/snesrecomp):
the recompiler turns the game's 65816 code into C, and the framework's runtime
provides the SNES hardware around it. This repository holds the game layer: the
recompiler configuration, the host code, our runtime patches, and the test
harness that keeps the compiled program in step with the interpreter.

> **You need your own copy of the game.** No ROM, no patch and no generated C is
> in this repository or its releases. The build reads your cartridge image and
> refuses any other.

## Status

- Plays from power-on to the ending in both editions.
- The compiled code covers 4,160 routine variants on the Japanese edition, with
  51 left to the interpreter on purpose (they manipulate the stack in ways the
  compiled calling convention cannot express).
- The 455,317-frame TAS (TASVideos publication 3180M) replays to the end with the
  compiled build and the interpreter-only build agreeing at all 7,588
  checkpoints, on both editions. See [TESTING.md](TESTING.md).
- Our framework changes are 20 numbered runtime patches in
  [`patches/snesrecomp/`](patches/snesrecomp), each with a header that states the
  problem, the measurement and an environment lever that turns it off.

## The cartridge

| Edition | What you supply | Working image (`vanilla/`) | SHA-256 of the working image |
|---|---|---|---|
| Japanese (development and gates) | *Front Mission - Gun Hazard (J)*, 3,145,728 bytes (headerless), SHA-256 `62f092a58750856189e05f1ae78a1796b8944acbf5f23fba61e87f73586795d2` | `gh-j.sfc` | same |
| English (Aeon Genesis v1.01) | the Japanese image above **plus** `ghazard.ips` v1.01 from Aeon Genesis's own release page | `gh-agtp.sfc` | `629ceb8b61902098d438482aedbc850194f8eff474cc4a34930821e486b4070a` |

The patch is Aeon Genesis's work and is not redistributed here. Its SHA-256 is
`5ac1c3885e9d7344e35e5fc85e0527157fe25c6859728be794f5e89195b60bd2` (it applies to
the headered image; `tools/rom_intake.py` handles that). Details:
[`rom/README.md`](rom/README.md).

## Quick start

```sh
tools/fetch-sources.sh                       # framework at the pinned commit + our patches
python3 tools/rom_intake.py rom/<your image> rom/ghazard.ips --out vanilla
(cd port && tools/regen.sh --rom ../vanilla/gh-agtp.sfc)
cmake -S port -B port/build -DGH_EDITION=agtp -DCMAKE_BUILD_TYPE=Release
cmake --build port/build -j
port/build/FrontMissionGunHazardSNESRecomp vanilla/gh-agtp.sfc
```

The full recipe, the Japanese edition, the browser build and the Windows build
are in [BUILDING.md](BUILDING.md).

## Repository map

| Path | What it is |
|---|---|
| `port/` | The game layer: `recomp/` (AGTP) and `recomp-jp/` configuration, coverage profiles, `src/` host code, CMake |
| `patches/snesrecomp/` | Runtime patches applied over the pinned framework |
| `tools/` | Fetch, intake, build and gate scripts; `tools/oracle/` is the reference-emulator harness |
| `web/` | Browser build (wasm core, a small local play server) and its native verifier `gh-verify` |
| `corpus/inputs/` | Our re-timing edit lists for the TAS (the movie itself is not shipped) |
| `docs/` | The target decision and the research notes worth keeping |

## Licence

Our code is under the PolyForm Noncommercial License 1.0.0 ([LICENSE](LICENSE)).
Third-party components and their licences are listed in
[THIRD_PARTY.md](THIRD_PARTY.md). The game, its content and anything generated
from it belong to their rights holders; this repository grants no rights to them.

*Front Mission* is a trademark of Square Enix. This is a fan project, not
affiliated with or endorsed by Square Enix or Nintendo.
