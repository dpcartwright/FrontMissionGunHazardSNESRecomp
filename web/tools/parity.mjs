// Native <-> wasm parity: the same fixed pad trace as `gh-verify ROM --trace N`
// (web/src/verify.c), printing the checkpoint hash every 60 frames.
//   node web/tools/parity.mjs web/build-wasm/sim.js ROM [N]
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const [simPath, romPath, nArg] = process.argv.slice(2);
const createGunHazard = createRequire(import.meta.url)(resolve(simPath));
const m = await createGunHazard();
const rom = readFileSync(romPath);
const p = m._sim_alloc(rom.length);
m.HEAPU8.set(rom, p);
if (m._sim_init(p, rom.length, 48000) !== 0) throw new Error('boot failed');
const audio = m._sim_alloc(2048 * 4);
const n = Number(nArg || 600);
const t0 = performance.now();
for (let i = 0; i < n; i++) {
  let pad = (i % 16) < 8 ? 0 : (1 << (Math.floor(i / 16) % 12));
  if (i < 400) pad = (i % 40) < 2 ? 0x8 : 0;
  m._sim_frame(pad);
  m._sim_audio(audio, 2048);
  if ((i + 1) % 60 === 0) console.log(`${i + 1} ${m.UTF8ToString(m._sim_hash_hex())}`);
}
const s = (performance.now() - t0) / 1000;
console.error(`${n} frames in ${s.toFixed(1)} s = ${(n / s).toFixed(0)} fps`);
