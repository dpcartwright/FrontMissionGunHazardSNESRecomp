# rom/

Put your own files here. Nothing in this directory except this README is ever
committed.

| File | What | Size | SHA-256 |
|---|---|---|---|
| your image, e.g. `Front Mission - Gun Hazard (J).sfc` | the Japanese cartridge, `[!]` dump | 3,145,728 bytes headerless (3,146,240 with a copier header) | `62f092a58750856189e05f1ae78a1796b8944acbf5f23fba61e87f73586795d2` (headerless) |
| `ghazard.ips` | Aeon Genesis English translation v1.01 (2004-08-13), from Aeon Genesis's release page | | `5ac1c3885e9d7344e35e5fc85e0527157fe25c6859728be794f5e89195b60bd2` |

The headerless image's SHA-1 is `65da5aea2b08ef8a540a86710d9f97a590184848` and
its MD5 `2fe3c9af984bd684e1fe681d2901587e` (the TASVideos game-version hashes).

Then:

    python3 tools/rom_intake.py rom/<your image> rom/ghazard.ips --out vanilla

writes `vanilla/gh-j.sfc` and `vanilla/gh-agtp.sfc`. The English image must
come out with SHA-256
`629ceb8b61902098d438482aedbc850194f8eff474cc4a34930821e486b4070a`; intake
recomputes the internal checksum the patch leaves at the Japanese value.
