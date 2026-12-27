# Third-party components

Nothing third-party is vendored in this repository. These are fetched or
supplied at build time:

| Component | Licence | How it is used |
|---|---|---|
| [snesrecomp](https://github.com/RetroPortingToolKit/snesrecomp) (recompiler and runtime) | PolyForm Noncommercial 1.0.0; its own `THIRD_PARTY_ATTRIBUTION.md` lists its components | Fetched by `tools/fetch-sources.sh` into `external/` at the commit in `external.pins`; our patches in `patches/snesrecomp/` modify it |
| BizHawk 1.11.6 `libsnes` (bsnes v087) | GPL (see the BizHawk tree) | Fetched by `tools/oracle/v087/build.sh` for the test harness only; the resulting `v087ref` binary combines it with `driver.cpp` and is GPL. It is never part of the game build |
| BizHawk 1.11.6 release, wine-mono 8.1.0 | their own licences | Downloaded and checksum-verified by `tools/oracle/bizhawk/run116.sh setup`, harness only |
| Emscripten SDK, mingw-w64, SDL | their own licences | Toolchains and libraries installed by you |
| Aeon Genesis English translation v1.01 | Aeon Genesis's terms | You supply `ghazard.ips`; it is never redistributed here |
| TAS 3180M by hetfield90 | TASVideos' terms | You download it from TASVideos; it is never redistributed here. `corpus/inputs/*.json` are our re-timing edits to it |

The game itself, and everything generated from it (`port/src/gen*`, builds,
recordings), belongs to its rights holders.
