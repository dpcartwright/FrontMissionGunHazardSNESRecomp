# Building

Everything here runs from the repository root on Linux (Ubuntu 24.04 was used;
WSL works). Nothing needs network access after step 1 except the optional
reference-emulator setup in [TESTING.md](TESTING.md).

**Tested from a clean clone** on 2026-12-26: steps 2-5 (English edition) on Ubuntu 24.04 under WSL
(gcc 13.3, CMake 3.28, cargo 1.97.1), and the built program boots and runs.

## 1. Prerequisites

| For | Needs |
|---|---|
| Regeneration | Python 3.10+, git |
| Native build | CMake 3.24+, a C/C++ compiler (gcc was used), the SDL and OpenGL development files the framework's runner needs |
| Browser build | Emscripten SDK 4.0.6 (`EMSDK` defaults to `~/emsdk`) |
| Windows build | `mingw-w64` (x86_64), cross-compiled from Linux |
| Harness tools | `python3-numpy`; `python3-pil` for contact sheets |

The framework lists its own optional dependencies in its README.

## 2. Fetch the framework

```sh
tools/fetch-sources.sh
```

This clones the framework named in `external.pins` into `external/snesrecomp`
(ignored by git), checks out the pinned commit and applies
`patches/snesrecomp/*.patch` in order. Re-running it is safe: a checkout already
at the pin is left alone and applied patches are skipped. `port/snesrecomp` is a
committed link to `../external/snesrecomp`.

## 3. Prepare the cartridge image

Put your image and Aeon Genesis's `ghazard.ips` v1.01 in `rom/`, then:

```sh
python3 tools/rom_intake.py rom/<image.sfc or .smc> rom/ghazard.ips --out vanilla
```

It accepts a headered or headerless image, checks it is the expected dump,
checks the patch, and writes `vanilla/gh-j.sfc` and `vanilla/gh-agtp.sfc`
(headerless). The script takes both files: it builds the Japanese image and
the patched English image in one pass.

## 4. Regenerate the C

```sh
cd port
tools/regen.sh --rom ../vanilla/gh-agtp.sfc                         # English -> src/gen
tools/regen.sh --cfg-dir recomp-jp --rom ../vanilla/gh-j.sfc        # Japanese -> src/gen-jp
cd ..
```

`port/src/gen*` is generated from your cartridge and is ignored by git. Never
commit or share it.

## 5. Native build

```sh
cmake -S port -B port/build    -DGH_EDITION=agtp -DCMAKE_BUILD_TYPE=Release
cmake -S port -B port/build-jp -DGH_EDITION=jp   -DCMAKE_BUILD_TYPE=Release
cmake --build port/build -j && cmake --build port/build-jp -j
port/build/FrontMissionGunHazardSNESRecomp vanilla/gh-agtp.sfc
```

`tools/run-headless.sh jp|agtp OUTDIR` runs a build with its own config and save
RAM in `OUTDIR`, so two runs never share a save file.

Keys (default): arrows, Z = B, X = A, A = Y, S = X, C/V = L/R, Enter = Start.

## 6. Browser build

```sh
tools/build-web.sh          # English; GH_EDITION=jp tools/build-web.sh for Japanese
```

It builds `web/build-native/gh-verify` (the native verifier, same core) and
`web/build-wasm/sim.{js,wasm}`, then checks that the two agree for 3,000 frames.
To play locally, copy `sim.js`/`sim.wasm` into `web/dist/` with the client files
from `web/client/` and run:

```sh
python3 web/server/serve.py --rom vanilla/gh-agtp.sfc --dist web/dist --data sessions
```

Sessions you play are recorded under `sessions/` (ignored by git) and replay
with `gh-verify`. See [`web/README.md`](web/README.md).

## 7. Windows build

```sh
tools/build-windows.sh
```

Cross-compiles `port/` with `tools/cmake/mingw-w64-x86_64.cmake` and, under
WSL, runs the executable against the Linux build for 3,000 frames (WRAM
parity). Ship the executable with your own image next to it.

## 8. Gate builds

The test harness uses two more builds per edition. See [TESTING.md](TESTING.md)
§5 for the commands:

- `web/build-native[-jp]/gh-verify`: the compiled build under test.
- `web/build-seed[-jp]/gh-verify`: the interpreter-only reference, generated with
  `--no-default-profiles` so every routine runs in the interpreter.
