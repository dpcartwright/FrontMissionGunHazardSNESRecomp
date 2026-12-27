# web/

The browser build: one wasm module that runs the whole machine, a small client,
and a local play server. The same core builds natively as `gh-verify`, which
replays recorded sessions and checks every hash.

| Path | What |
|---|---|
| `src/sim.c`, `sim.h` | The core's ABI: boot, one frame, picture, sound, resume snapshot, checkpoint hash |
| `src/host_web.c` | The framework's host contract for a single-threaded headless machine |
| `src/verify.c` | `gh-verify`: replays a session chain from power-on and compares checkpoints |
| `client/` | `index.html`, `app.js`: canvas, audio, keyboard and gamepad, session recording |
| `server/serve.py` | Local play server: serves `dist/`, stores sessions under `--data`, HTTPS for gamepads |
| `tools/*.mjs` | Node checks: native/wasm parity, snapshot resume, replay |

Build: `tools/build-web.sh` (see [../BUILDING.md](../BUILDING.md) §6). Then put
`web/build-wasm/sim.js`, `sim.wasm` and the files from `client/` in `web/dist/`
and run `python3 web/server/serve.py --rom vanilla/gh-agtp.sfc --dist web/dist --data sessions`.
The server binds every interface by default (`--bind 127.0.0.1` keeps it local);
`--http`/`--https` choose the ports.

Recorded sessions replay with
`web/build-native/gh-verify vanilla/gh-agtp.sfc sessions/<id>`.
