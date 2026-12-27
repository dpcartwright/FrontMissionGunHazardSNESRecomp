// Does a snapshot (state slot, Continue) from build A resume on build B?
//   node web/tools/snapshot-xbuild.mjs A/sim.js B/sim.js ROM N M
// Runs A for N frames, snapshots, loads that into B, then runs both M more frames and compares
// the checkpoint hash every 60. Input: the parity pad trace, or INPUTS=inputs.bin (u16 per frame).
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
const [a, b, romPath, N, M] = process.argv.slice(2);
const rom = readFileSync(romPath);
async function boot(sim) {
  const m = await createRequire(import.meta.url)(resolve(sim))();
  const p = m._sim_alloc(rom.length); m.HEAPU8.set(rom, p);
  if (m._sim_init(p, rom.length, 48000) !== 0) throw new Error('boot');
  m.audio = m._sim_alloc(2048 * 4); return m;
}
const inp = process.env.INPUTS ? readFileSync(process.env.INPUTS) : null;
const pad = i => inp ? (inp[2 * i] | (inp[2 * i + 1] << 8))
  : (i < 400 ? ((i % 40) < 2 ? 8 : 0) : ((i % 16) < 8 ? 0 : (1 << (Math.floor(i / 16) % 12))));
const A = await boot(a), B = await boot(b);
for (let i = 0; i < +N; i++) { A._sim_frame(pad(i)); A._sim_audio(A.audio, 2048); }
const cap = A._sim_save_bound(), sp = A._sim_alloc(cap), n = A._sim_save(sp, cap);
const snap = A.HEAPU8.slice(sp, sp + n);
const bp = B._sim_alloc(n); B.HEAPU8.set(snap, bp);
console.log('load rc', B._sim_load(bp, n), 'frame', B._sim_frame_count());
let bad = 0;
for (let i = +N; i < +N + +M; i++) {
  A._sim_frame(pad(i)); A._sim_audio(A.audio, 2048); B._sim_frame(pad(i)); B._sim_audio(B.audio, 2048);
  if ((i + 1) % 60 === 0) { const ha = A.UTF8ToString(A._sim_hash_hex()), hb = B.UTF8ToString(B._sim_hash_hex()); if (ha !== hb && bad++ === 0) console.log('first mismatch', i + 1, ha, hb); }
}
console.log('mismatched checkpoints', bad, 'of', Math.floor(+M / 60));
process.exit(bad ? 2 : 0);
