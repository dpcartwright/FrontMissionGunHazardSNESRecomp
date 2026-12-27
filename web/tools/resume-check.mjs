// A resume snapshot must continue exactly as the uninterrupted run, or a
// session chain stops replaying at the first "Continue":
//   node web/tools/resume-check.mjs web/build-wasm/sim.js ROM
// Run A: 2400 frames straight. Run B (fresh module): 1200 frames, save; run C
// (another fresh module): boot, load B's snapshot, play frames 1200..2400.
// Same pad trace throughout; every 60-frame checkpoint of C must equal A's.
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

const [simPath, romPath] = process.argv.slice(2);
const createGunHazard = createRequire(import.meta.url)(resolve(simPath));
const rom = readFileSync(romPath);
const pad = i => (i < 400 ? ((i % 40) < 2 ? 0x8 : 0) : ((i % 16) < 8 ? 0 : (1 << (Math.floor(i / 16) % 12))));

async function boot() {
  const m = await createGunHazard();
  const p = m._sim_alloc(rom.length);
  m.HEAPU8.set(rom, p);
  if (m._sim_init(p, rom.length, 48000) !== 0) throw new Error('boot failed');
  m.audio = m._sim_alloc(2048 * 4);
  return m;
}
function run(m, from, to, out) {
  for (let i = from; i < to; i++) {
    m._sim_frame(pad(i));
    m._sim_audio(m.audio, 2048);
    if ((i + 1) % 60 === 0 && out) out.set(i + 1, m.UTF8ToString(m._sim_hash_hex()));
  }
}
const A = new Map();
run(await boot(), 0, 2400, A);
const b = await boot();
run(b, 0, 1200, null);
const cap = b._sim_save_bound();
const buf = b._sim_alloc(cap);
const n = b._sim_save(buf, cap);
if (!n) throw new Error('save failed');
const snap = b.HEAPU8.slice(buf, buf + n);
console.log(`snapshot ${n} bytes (bound ${cap})`);
const c = await boot();
const q = c._sim_alloc(n);
c.HEAPU8.set(snap, q);
if (c._sim_load(q, n) !== 0) throw new Error('load failed');
if (c._sim_frame_count() !== 1200) throw new Error('frame count not restored');
const C = new Map();
run(c, 1200, 2400, C);
let bad = 0;
for (const [f, h] of C) if (A.get(f) !== h) { if (!bad++) console.log(`MISMATCH at ${f}: ${A.get(f)} vs ${h}`); }
console.log(bad ? `RESUME-FAIL ${bad}/${C.size}` : `RESUME-OK ${C.size} checkpoints`);
process.exit(bad ? 2 : 0);
