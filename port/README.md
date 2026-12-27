# port/

The game layer, in the layout of the framework's game template:

| Path | What |
|---|---|
| `.recomp.json`, `rom_identity.txt`, `rom_identity_jp.txt` | Project identity and the cartridge hashes the build checks |
| `recomp/` | Recompiler configuration for the English (Aeon Genesis) edition: bank configs, symbols, coverage profiles, `generate.toml` |
| `recomp-jp/` | The Japanese edition's configuration (shared files are links into `recomp/`) |
| `src/` | Host code: `game_rtl.c` (game-specific runtime glue), `main.c`, `host_contract.c`, `gen_stubs.c` |
| `tools/regen.sh` | Regenerates `src/gen` (or `src/gen-jp` with `--cfg-dir recomp-jp`) from your image |
| `CMakeLists.txt` | Native build; `-DGH_EDITION=agtp|jp` |

See [../BUILDING.md](../BUILDING.md).
