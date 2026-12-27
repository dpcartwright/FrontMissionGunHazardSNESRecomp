// Replay recorded sessions on the wasm core, the counterpart of gh-verify
// (web/src/verify.c): each DIR's inputs.bin from meta.json's start_frame, every checks.txt hash
// compared.
//   node web/tools/replay.mjs web/build-wasm/sim.js ROM DIR [DIR...]
// GH_APU_OFFSETS=V0,V1,... sets each session's starting APU re-anchor offset (see verify.c).
// GH_LOAD_SNAP=P starts from a page snapshot (see verify.c).
import { createRequire } from 'node:module';
import { readFileSync, existsSync } from 'node:fs';
import { resolve, join } from 'node:path';

const [simPath, romPath, ...dirs] = process.argv.slice(2);
const createGunHazard = createRequire(import.meta.url)(resolve(simPath));
const m = await createGunHazard();
const rom = readFileSync(romPath);
const p = m._sim_alloc(rom.length);
m.HEAPU8.set(rom, p);
if (m._sim_init(p, rom.length, 48000) !== 0) throw new Error('boot failed');
const audio = m._sim_alloc(2048 * 4);

const metas = dirs.map(d => JSON.parse(readFileSync(join(d, 'meta.json'), 'utf8')));
// GH_LOAD_SNAP=P: start from a page snapshot instead of power-on, as gh-verify: sessions
// that end at or before its frame are skipped; the one holding it loads it after its settings.
let snap = process.env.GH_LOAD_SNAP ? readFileSync(process.env.GH_LOAD_SNAP) : null;
const snapFrame = snap ? snap.readUInt32LE(4) : 0;
let checked = 0, mismatched = 0;
for (let di = 0; di < dirs.length; di++) {
  const dir = dirs[di], meta = metas[di];
  const limit = di + 1 < dirs.length ? metas[di + 1].start_frame : Infinity;
  if (snap && limit <= snapFrame) continue;
  if (snap && snapFrame < meta.start_frame)
    throw new Error(`${process.env.GH_LOAD_SNAP}: snapshot frame ${snapFrame} is not in the chain`);
  if (!snap && meta.start_frame !== m._sim_frame_count())
    throw new Error(`${dir} starts at ${meta.start_frame}, chain is at ${m._sim_frame_count()}`);
  // GH_APU_OFFSETS: per-session start value of the APU re-anchor offset, as gh-verify.
  const offs = (process.env.GH_APU_OFFSETS || '').split(',');
  if (process.env.GH_APU_OFFSETS && di < offs.length && m._sim_set_apu_offset) {
    if (offs[di] === 'f') m._sim_set_apu_offset(0);
    else if (offs[di] !== '-' && offs[di] !== '') m._sim_set_apu_offset(Number(offs[di]));
  }
  if (snap) {
    const sp = m._sim_alloc(snap.length);
    m.HEAPU8.set(snap, sp);
    if (m._sim_load(sp, snap.length) !== 0 || m._sim_frame_count() !== snapFrame)
      throw new Error(`${process.env.GH_LOAD_SNAP}: does not load on this build`);
    m._sim_free(sp);
    snap = null;
  }
  const inputs = readFileSync(join(dir, 'inputs.bin'));
  const checks = new Map();
  const ck = join(dir, 'checks.txt');
  if (existsSync(ck))
    for (const line of readFileSync(ck, 'utf8').split('\n')) {
      const [f, h] = line.split(' ');
      if (h) checks.set(Number(f), h);
    }
  // Inputs before a loaded snapshot's frame are skipped (0 when the chain is contiguous).
  for (let i = 2 * (m._sim_frame_count() - meta.start_frame); i + 1 < inputs.length && m._sim_frame_count() < limit; i += 2) {
    m._sim_frame(inputs[i] | (inputs[i + 1] << 8));
    m._sim_audio(audio, 2048);
    const want = checks.get(m._sim_frame_count());
    if (want === undefined) continue;
    checked++;
    const got = m.UTF8ToString(m._sim_hash_hex());
    if (got !== want && mismatched++ === 0)
      console.log(`MISMATCH ${dir} frame ${m._sim_frame_count()}: recorded ${want}, wasm ${got}`);
  }
}
if (m._sim_apu_offset) console.log(`apu offset ${m._sim_apu_offset()}`);
console.log(`${checked} checkpoints compared, ${mismatched} mismatched, final frame ${m._sim_frame_count()}, ` +
            `hash ${m.UTF8ToString(m._sim_hash_hex())}`);
process.exit(mismatched ? 2 : 0);
