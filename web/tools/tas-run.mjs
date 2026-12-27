// Feed a converted TAS (tools/smv_to_input.py "frame:count:hex" form) into the
// wasm core, print the checkpoint hash every 60 frames, and write a PNG at
// each requested frame.
//   node web/tools/tas-run.mjs web/build-wasm/sim.js ROM INPUT.txt FRAMES OUTDIR [shot,shot,...]
// Also writes OUTDIR/session/{meta.json,inputs.bin,checks.txt}, the same layout
// the play server records, so `gh-verify ROM OUTDIR/session` replays it
// natively and checks every hash (native = wasm over the whole movie).
import { createRequire } from 'node:module';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { resolve, join } from 'node:path';
import { deflateSync } from 'node:zlib';

const [simPath, romPath, inputPath, nArg, outDir, shotsArg] = process.argv.slice(2);
const n = Number(nArg);
const shots = new Set((shotsArg || '').split(',').filter(Boolean).map(Number));
mkdirSync(join(outDir, 'session'), { recursive: true });

// Expand "frame:count:hex" rows (1-based movie frames) into one word a frame.
const pads = new Uint16Array(n);
for (const line of readFileSync(inputPath, 'utf8').split('\n')) {
  if (!line || line.startsWith('#')) continue;
  const [f, c, h] = line.split(':');
  const v = parseInt(h, 16);
  for (let i = 0; i < Number(c); i++) { const at = Number(f) - 1 + i; if (at < n) pads[at] = v; }
}

const crcTable = new Uint32Array(256).map((_, k) => {
  let c = k; for (let j = 0; j < 8; j++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0;
});
const crc = b => { let c = ~0; for (const x of b) c = crcTable[(c ^ x) & 255] ^ (c >>> 8); return ~c >>> 0; };
function png(rgba, w, h) {
  const raw = Buffer.alloc((w * 4 + 1) * h);
  for (let y = 0; y < h; y++) rgba.copy(raw, y * (w * 4 + 1) + 1, y * w * 4, (y + 1) * w * 4);
  const chunk = (type, data) => {
    const len = Buffer.alloc(4); len.writeUInt32BE(data.length);
    const td = Buffer.concat([Buffer.from(type), data]);
    const c = Buffer.alloc(4); c.writeUInt32BE(crc(td));
    return Buffer.concat([len, td, c]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4); ihdr[8] = 8; ihdr[9] = 6;
  return Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ihdr),
    chunk('IDAT', deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]);
}

const createGunHazard = createRequire(import.meta.url)(resolve(simPath));
const m = await createGunHazard();
const rom = readFileSync(romPath);
const p = m._sim_alloc(rom.length);
m.HEAPU8.set(rom, p);
if (m._sim_init(p, rom.length, 48000) !== 0) throw new Error('boot failed');
const audio = m._sim_alloc(2048 * 4);
const checks = [];
for (let i = 0; i < n; i++) {
  m._sim_frame(pads[i]);
  m._sim_audio(audio, 2048);
  const f = i + 1;
  if (f % 60 === 0) checks.push(`${f} ${m.UTF8ToString(m._sim_hash_hex())}`);
  if (shots.has(f)) {
    const px = Buffer.from(m.HEAPU8.slice(m._sim_pixels(), m._sim_pixels() + 256 * 224 * 4));
    for (let k = 0; k < px.length; k += 4) { const b = px[k]; px[k] = px[k + 2]; px[k + 2] = b; px[k + 3] = 255; }
    writeFileSync(join(outDir, `f${String(f).padStart(5, '0')}.png`), png(px, 256, 224));
  }
}
writeFileSync(join(outDir, 'session', 'meta.json'), JSON.stringify({ start_frame: 0, source: inputPath }) + '\n');
writeFileSync(join(outDir, 'session', 'inputs.bin'), Buffer.from(pads.buffer));
writeFileSync(join(outDir, 'session', 'checks.txt'), checks.join('\n') + '\n');
console.log(`${n} frames, final ${checks.at(-1)}`);
