// Gun Hazard in the browser: run the wasm core at the SNES field rate, draw, play
// sound, read keyboard/gamepad, and record the session to the local server
// (web/server/serve.py) so it can be replayed natively (web/src/verify.c).
//
// Host-side extras (none of them reach the machine except through the pad word
// it records): pause, fast-forward, save-state slots, turbo buttons, remapping,
// fullscreen. Loading a state starts a child session at the state's frame, the
// same chaining "Continue" uses, so the recording stays replayable from power-on.
'use strict';

const FIELD_HZ = 21477270 / 357368;  // NTSC master clock / clocks per field
const CHECK_EVERY = 60;              // frames between checkpoint hashes
const FLUSH_EVERY = 300;             // frames between input uploads (~5 s)
const SAVE_EVERY = 1800;             // frames between resume snapshots (~30 s)
const FF_BUDGET_MS = 12;             // fast-forward: frame time spent per animation frame
const FF_MAX = 8;                    // ... and at most this many fields
const RATE = 48000;

// SNES_PAD_* bits (runner/src/snes_overlay_draw.h)
const B = 1, Y = 2, SELECT = 4, START = 8, UP = 16, DOWN = 32, LEFT = 64, RIGHT = 128,
  A = 256, X = 512, L = 1024, R = 2048;
const RESET = 0x8000;  // SIM_PAD_RESET (web/src/sim.h): the console's reset button, recorded with the pads
const BUTTONS = [['Up', UP], ['Down', DOWN], ['Left', LEFT], ['Right', RIGHT], ['B', B], ['A', A],
  ['Y', Y], ['X', X], ['L', L], ['R', R], ['Start', START], ['Select', SELECT]];
const DEFAULT_KEYS = {
  ArrowUp: UP, ArrowDown: DOWN, ArrowLeft: LEFT, ArrowRight: RIGHT,
  KeyZ: B, KeyX: A, KeyA: Y, KeyS: X, KeyQ: L, KeyW: R, Enter: START, ShiftRight: SELECT,
};
const DEFAULT_TURBO = { KeyC: Y, KeyD: B };   // Y = shoot, B = jump in the default control type
// Standard-mapping gamepad: bottom/right/left/top face buttons = B/A/Y/X.
const DEFAULT_PAD = { 0: B, 1: A, 2: Y, 3: X, 4: L, 5: R, 8: SELECT, 9: START,
  12: UP, 13: DOWN, 14: LEFT, 15: RIGHT };
const PAD_FF = 7;                    // right trigger: hold to fast-forward
const TURBO_HALF = 2;                // turbo: 2 fields pressed, 2 released (15 Hz)
// Fixed host keys; a binding that uses one of these is refused.
const HOTKEYS = { KeyP: 'pause', Pause: 'pause', Tab: 'ff', F2: 'save', F4: 'load' };

const $ = id => document.getElementById(id);
let noteUntil = 0;     // a message stays up this long before the fps line replaces it
const status = msg => { $('status').textContent = msg; noteUntil = performance.now() + 2500; };

function loadMap(name, fallback) {
  try {
    const v = JSON.parse(localStorage.getItem(name));
    if (v && typeof v === 'object') return v;
  } catch (e) { /* fall through */ }
  return { ...fallback };
}
let keys = loadMap('gh-keys', DEFAULT_KEYS);
let turbo = loadMap('gh-turbo', DEFAULT_TURBO);
let padMap = loadMap('gh-pad', DEFAULT_PAD);
// Display only (web/src/sim.c render flags): 1 = span renderer, 8 = no per-line sprite limit.
let spriteLimit = localStorage.getItem('gh-sprite-limit') === '1';
const applySprites = () => {
  if (m) m._sim_set_render_flags(spriteLimit ? 1 : 1 | 8);
  $('sprites').textContent = `Sprite limit: ${spriteLimit ? 'on' : 'off'}`;
};
const storeMaps = () => {
  localStorage.setItem('gh-keys', JSON.stringify(keys));
  localStorage.setItem('gh-turbo', JSON.stringify(turbo));
  localStorage.setItem('gh-pad', JSON.stringify(padMap));
};

let m;                 // the wasm module
let held = 0;          // keyboard bits
let heldTurbo = 0;     // keyboard turbo bits
let ffKey = false;
let paused = false;
let busy = false;      // a state load is in flight: don't step
let cur = null;        // { sid, startFrame, pads, sent, checks }: the session being recorded
let queue = Promise.resolve();  // uploads run one at a time, in order
let lastSaved = '';
let slot = 1;
let capture = null;    // remap UI: { kind: 'key'|'turbo'|'pad', bit } while waiting for input

function gamepads() {
  try { return navigator.getGamepads ? [...navigator.getGamepads()].filter(Boolean) : []; } catch (e) { return []; }
}

function readPad(frame) {
  let bits = held, tbits = heldTurbo, ff = ffKey;
  for (const gp of gamepads()) {
    for (const [i, bit] of Object.entries(padMap)) if (gp.buttons[i] && gp.buttons[i].pressed) bits |= bit;
    if (gp.buttons[PAD_FF] && gp.buttons[PAD_FF].pressed) ff = true;
    const [ax, ay] = gp.axes;
    if (ax < -0.5) bits |= LEFT; else if (ax > 0.5) bits |= RIGHT;
    if (ay < -0.5) bits |= UP; else if (ay > 0.5) bits |= DOWN;
  }
  if (Math.floor(frame / TURBO_HALF) % 2 === 0) bits |= tbits;
  return { bits, ff };
}

function bindingOf(map, bit) {
  return Object.keys(map).filter(k => map[k] === bit);
}

addEventListener('keydown', e => {
  if (capture) {
    e.preventDefault();
    if (e.code === 'Escape') { capture = null; renderControls(); return; }
    if (HOTKEYS[e.code] || capture.kind === 'pad') return;
    const map = capture.kind === 'key' ? keys : turbo;
    delete keys[e.code]; delete turbo[e.code];  // one key, one job
    for (const k of bindingOf(map, capture.bit)) delete map[k];
    map[e.code] = capture.bit;
    capture = null; storeMaps(); renderControls();
    return;
  }
  if (e.code === 'Escape' && !$('panel').hidden) { $('panel').hidden = true; e.preventDefault(); return; }
  const hot = HOTKEYS[e.code];
  if (hot) {
    e.preventDefault();
    if (e.repeat) return;
    if (hot === 'pause') togglePause();
    else if (hot === 'ff') ffKey = true;
    else if (hot === 'save') saveState(slot);
    else if (hot === 'load') loadState(slot);
    return;
  }
  if (keys[e.code]) { held |= keys[e.code]; e.preventDefault(); }
  if (turbo[e.code]) { heldTurbo |= turbo[e.code]; e.preventDefault(); }
});
addEventListener('keyup', e => {
  if (HOTKEYS[e.code] === 'ff') { ffKey = false; e.preventDefault(); }
  if (keys[e.code]) { held &= ~keys[e.code]; e.preventDefault(); }
  if (turbo[e.code]) { heldTurbo &= ~turbo[e.code]; e.preventDefault(); }
});
addEventListener('blur', () => { held = 0; heldTurbo = 0; ffKey = false; });

// ── server ────────────────────────────────────────────────────────────────

// Every request has a deadline and is retried: one upload that stalls on the network (a
// browser can sit on it for five minutes) must not hold up every save behind it. All the
// uploads are idempotent: inputs carry their offset, snapshots overwrite, a repeated
// checks line is skipped by the verifiers.
let uploading = 0;     // queued uploads not yet done, shown on the status line
async function post(url, body, type = 'application/octet-stream', timeoutMs = 20000) {
  let lastErr;
  for (let attempt = 0; attempt < 4; attempt++) {
    if (attempt) await new Promise(r => setTimeout(r, 1000 * attempt));
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), timeoutMs);
    try {
      const r = await fetch(url, { method: 'POST', body, headers: { 'Content-Type': type }, signal: ctl.signal });
      const json = await r.json().catch(() => ({}));
      if (r.status >= 500) { lastErr = new Error(`HTTP ${r.status}`); continue; }
      return { status: r.status, json };
    } catch (e) {
      lastErr = e.name === 'AbortError' ? new Error('timed out') : e;
    } finally {
      clearTimeout(timer);
    }
  }
  throw lastErr;
}

// Run `task` after every upload queued before it.
function enqueue(task, onError) {
  uploading++;
  const run = queue.then(task).finally(() => { uploading--; });
  queue = run.catch(onError);
  return run;
}

// Upload `s`'s pads and checks. The session object is bound at call time, so a
// switch to a child session cannot send one session's pads to another.
async function sendInputs(s) {
  while (s.sent < s.pads.length) {
    const chunk = Uint16Array.from(s.pads.slice(s.sent));
    const r = await post(`/api/session/${s.sid}/inputs?from=${s.sent}`, chunk.buffer);
    if (r.status === 409) { s.sent = r.json.expected; continue; }
    if (r.status !== 200) throw new Error(`inputs upload ${r.status}`);
    s.sent += chunk.length;
  }
  if (s.checks.length) {
    const lines = s.checks;
    s.checks = [];
    try {
      await post(`/api/session/${s.sid}/checks`, lines.join('\n') + '\n', 'text/plain');
    } catch (e) {
      s.checks = lines.concat(s.checks);  // keep them for the next flush
      throw e;
    }
  }
}

function flushInputs(s = cur) {
  enqueue(() => sendInputs(s), e => status(`upload failed: ${e.message} (will retry)`));
  return queue;
}

async function openSession(parent) {
  const startFrame = m._sim_frame_count();
  const r = await post('/api/session', JSON.stringify({
    start_frame: startFrame, parent, build: 'web+apu-offset',
  }), 'application/json');
  if (!r.json.sid) throw new Error('server refused the session');
  cur = { sid: r.json.sid, startFrame, pads: [], sent: 0, checks: [] };
}

function snapshot() {
  const cap = m._sim_save_bound();
  const p = m._sim_alloc(cap);
  const n = m._sim_save(p, cap);
  const snap = n ? m.HEAPU8.slice(p, p + n) : null;
  m._sim_free(p);
  return snap;
}

function restore(snap) {
  const p = m._sim_alloc(snap.length);
  m.HEAPU8.set(snap, p);
  const rc = m._sim_load(p, snap.length);
  m._sim_free(p);
  return rc;
}

// Snapshot now, at the frame boundary, and store it at `url` once the inputs
// up to here are uploaded: the server never holds a snapshot past its log.
function uploadSnapshot(url, what) {
  const frame = m._sim_frame_count();
  const snap = snapshot();
  if (!snap) { status(`${what} failed: no snapshot`); return { done: Promise.reject(new Error('no snapshot')), frame, snap }; }
  const s = cur;
  const done = enqueue(async () => {
    await sendInputs(s);
    const r = await post(`${url}${url.includes('?') ? '&' : '?'}sid=${s.sid}&frame=${frame}`, snap,
                         'application/octet-stream', 30000);
    if (r.status !== 200) throw new Error(`${what} ${r.status}`);
  }, e => status(`${what} failed: ${e.message}`));
  return { done, frame, snap };
}

// The Continue point: only the newest matters, so a save that finds the previous one still
// waiting in the queue replaces it instead of queueing a second 1 MB upload behind it.
let resumeWaiting = null;  // { snap, frame, s } not yet started
function saveResume() {
  const frame = m._sim_frame_count();
  const snap = snapshot();
  if (!snap) { status('save failed: no snapshot'); return Promise.resolve(false); }
  if (resumeWaiting) {
    Object.assign(resumeWaiting, { snap, frame, s: cur });
    return resumeWaiting.done;
  }
  const job = resumeWaiting = { snap, frame, s: cur };
  job.done = enqueue(async () => {
    if (resumeWaiting === job) resumeWaiting = null;  // later saves queue a new upload
    await sendInputs(job.s);
    const r = await post(`/api/resume?sid=${job.s.sid}&frame=${job.frame}`, job.snap,
                         'application/octet-stream', 30000);
    if (r.status !== 200) throw new Error(`save ${r.status}`);
    lastSaved = new Date().toLocaleTimeString();
  }, e => status(`save failed: ${e.message}`)).then(() => true, () => false);
  return job.done;
}

// Save states are kept in the page as well as on the server: loading one saved in this page
// does not wait for the network. A reload starts with only the server's copies.
const localStates = {};    // slot -> { snap, sid, frame }
function saveState(n) {
  if (!cur || busy) return;
  const { done, frame, snap } = uploadSnapshot(`/api/state?slot=${n}`, `state ${n}`);
  if (!snap) return;
  localStates[n] = { snap, sid: cur.sid, frame };  // its session exists already: no need to wait
  status(`state ${n} saved at frame ${frame}` + (uploading > 1 ? ' (uploading)' : ''));
  done.then(() => { refreshSlots(); }, () => {});
}

async function loadState(n) {
  if (!cur || busy) return;
  busy = true;
  try {
    let meta, snap;
    if (localStates[n]) {
      ({ snap } = localStates[n]);
      meta = { sid: localStates[n].sid, frame: localStates[n].frame };
    } else {
      const res = await fetch('/api/states');
      const metas = await res.json();
      meta = metas[n];
      if (!meta) { status(`state ${n} is empty`); return; }
      snap = new Uint8Array(await (await fetch(`/api/state.snap?slot=${n}`)).arrayBuffer());
    }
    const before = snapshot();
    const rc = restore(snap);
    if (rc !== 0 || m._sim_frame_count() !== meta.frame) {
      if (before) restore(before);
      status(`state ${n} does not load on this build (${rc})`);
      return;
    }
    flushInputs(cur);               // finish the session we are leaving (queued, not awaited:
                                    // a slow upload must not freeze the game)
    await openSession(meta.sid);    // its parent is the session the state came from
    draw();
    status(`loaded state ${n} (frame ${meta.frame})`);
  } catch (e) {
    status(`load failed: ${e.message}`);
  } finally {
    busy = false;
  }
}

async function refreshSlots() {
  let metas = {};
  try { metas = await (await fetch('/api/states')).json(); } catch (e) { /* offline */ }
  for (const opt of $('slot').options) {
    const meta = metas[opt.value];
    opt.textContent = `Slot ${opt.value}` + (meta ? ` · frame ${meta.frame} · ${meta.saved}` : ' · empty');
  }
}

// ── sound ────────────────────────────────────────────────────────────────

let actx, nextTime = 0;
const audioBuf = new Int16Array(4096 * 2);
let audioPtr = 0;

function pumpAudio() {
  const n = m._sim_audio(audioPtr, 4096);
  if (!n || !actx) return;
  audioBuf.set(m.HEAP16.subarray(audioPtr >> 1, (audioPtr >> 1) + n * 2));
  const buf = actx.createBuffer(2, n, RATE);
  const l = buf.getChannelData(0), r = buf.getChannelData(1);
  for (let i = 0; i < n; i++) { l[i] = audioBuf[i * 2] / 32768; r[i] = audioBuf[i * 2 + 1] / 32768; }
  const now = actx.currentTime;
  if (nextTime < now + 0.02) nextTime = now + 0.06;   // underrun: re-lead
  if (nextTime > now + 0.3) return;                   // too far ahead: drop this chunk
  const src = actx.createBufferSource();
  src.buffer = buf;
  src.connect(actx.destination);
  src.start(nextTime);
  nextTime += n / RATE;
}

// ── the loop ─────────────────────────────────────────────────────────────

const ctx2d = $('screen').getContext('2d');
const image = ctx2d.createImageData(256, 224);
const rgba = new Uint32Array(image.data.buffer);

function draw() {
  const px = new Uint32Array(m.HEAPU8.buffer, m._sim_pixels(), 256 * 224);
  for (let i = 0; i < px.length; i++) {
    const v = px[i];  // PPU writes B,G,R,x bytes; the canvas wants R,G,B,A
    rgba[i] = 0xff000000 | ((v & 0xff) << 16) | (v & 0xff00) | ((v >> 16) & 0xff);
  }
  ctx2d.putImageData(image, 0, 0);
  if (paused) {
    ctx2d.fillStyle = 'rgba(0,0,0,0.5)';
    ctx2d.fillRect(0, 96, 256, 32);
    ctx2d.fillStyle = '#fff';
    ctx2d.font = '16px system-ui, sans-serif';
    ctx2d.textAlign = 'center';
    ctx2d.fillText('PAUSED', 128, 117);
  }
}

let resetPending = false;  // the Reset button: applied to the next frame's pad word
function step(pad) {
  if (resetPending) { pad |= RESET; resetPending = false; }
  m._sim_frame(pad);
  cur.pads.push(pad);
  const f = m._sim_frame_count();
  if (f % CHECK_EVERY === 0) cur.checks.push(`${f} ${m.UTF8ToString(m._sim_hash_hex())}`);
  if (f % SAVE_EVERY === 0) saveResume();
  else if (f % FLUSH_EVERY === 0) flushInputs();
}

function togglePause() {
  if (!cur) return;
  paused = !paused;
  $('pause').textContent = paused ? 'Resume' : 'Pause';
  if (paused) { draw(); saveResume(); }
}

let last = 0, acc = 0, shown = 0, fpsFrames = 0, fpsT = 0, ffShown = false;
function tick(t) {
  requestAnimationFrame(tick);
  pollPadCapture();
  if (!last) { last = t; fpsT = t; return; }
  acc += (t - last) / 1000;
  last = t;
  if (acc > 0.25) acc = 1 / FIELD_HZ;   // tab was away or the machine is too slow: don't race
  let ran = 0;
  if (!paused && !busy) {
    let pad = readPad(m._sim_frame_count());
    if (pad.ff) {
      const until = performance.now() + FF_BUDGET_MS;
      do {
        step(pad.bits); ran++;
        pad = readPad(m._sim_frame_count());
      } while (ran < FF_MAX && performance.now() < until);
      acc = 0;
    } else {
      while (acc >= 1 / FIELD_HZ && ran < 4) {
        step(pad.bits); acc -= 1 / FIELD_HZ; ran++;
        pad = readPad(m._sim_frame_count());
      }
    }
    ffShown = pad.ff;
  } else {
    acc = 0;
  }
  if (ran) { draw(); pumpAudio(); fpsFrames += ran; }
  if (t - fpsT > 1000) {
    shown = Math.round(fpsFrames * 1000 / (t - fpsT));
    fpsFrames = 0; fpsT = t;
    if (!paused && !busy && t > noteUntil) {
      $('status').textContent = (`frame ${m._sim_frame_count()} · ${shown} fps${ffShown ? ' (fast-forward)' : ''}` +
        ` · session ${cur.sid}` + (lastSaved ? ` · saved ${lastSaved}` : '') +
        (uploading > 1 ? ` · uploading ${uploading - 1} save${uploading > 2 ? 's' : ''}` : ''));
    }
  }
}

async function begin(resume) {
  $('start').style.display = 'none';
  actx = new AudioContext({ sampleRate: RATE });
  if (resume) {
    const snap = new Uint8Array(await (await fetch('/api/resume.snap')).arrayBuffer());
    const rc = restore(snap);
    if (rc !== 0) { status(`could not load the save (${rc})`); return; }
  }
  try {
    await openSession(resume ? resume.sid : null);
  } catch (e) {
    status(e.message); return;
  }
  $('bar').hidden = false;
  refreshSlots();
  requestAnimationFrame(tick);
}

// ── controls panel ───────────────────────────────────────────────────────

const keyName = code => code.replace(/^Key/, '').replace(/^Digit/, '').replace(/^Arrow/, '');

function renderControls() {
  const rows = BUTTONS.map(([name, bit]) => {
    const cell = (kind, map, label) => {
      const waiting = capture && capture.kind === kind && capture.bit === bit;
      const text = waiting ? 'press…' : (bindingOf(map, bit).map(label).join(', ') || '—');
      return `<td><button data-kind="${kind}" data-bit="${bit}">${text}</button></td>`;
    };
    return `<tr><th>${name}</th>${cell('key', keys, keyName)}` +
      `${cell('turbo', turbo, keyName)}${cell('pad', padMap, i => `button ${i}`)}</tr>`;
  });
  $('maps').innerHTML = '<tr><th></th><th>Key</th><th>Turbo key</th><th>Gamepad</th></tr>' + rows.join('');
  for (const b of $('maps').querySelectorAll('button')) {
    b.onclick = () => {
      capture = { kind: b.dataset.kind, bit: Number(b.dataset.bit) };
      renderControls();
    };
    b.oncontextmenu = e => {   // right-click clears a binding
      e.preventDefault();
      const map = { key: keys, turbo, pad: padMap }[b.dataset.kind];
      for (const k of bindingOf(map, Number(b.dataset.bit))) delete map[k];
      storeMaps(); renderControls();
    };
  }
}

// While a gamepad cell waits, the first button pressed (and not held when the
// wait began) becomes the binding.
let padHeldAtCapture = null;
function pollPadCapture() {
  if (!capture || capture.kind !== 'pad') { padHeldAtCapture = null; return; }
  const pressed = new Set();
  for (const gp of gamepads()) gp.buttons.forEach((b, i) => { if (b.pressed) pressed.add(String(i)); });
  if (!padHeldAtCapture) { padHeldAtCapture = pressed; return; }
  for (const i of pressed) {
    if (padHeldAtCapture.has(i) || Number(i) === PAD_FF) continue;
    delete padMap[i];
    for (const k of bindingOf(padMap, capture.bit)) delete padMap[k];
    padMap[i] = capture.bit;
    capture = null; storeMaps(); renderControls();
    return;
  }
  for (const i of [...padHeldAtCapture]) if (!pressed.has(i)) padHeldAtCapture.delete(i);
}

$('controls').onclick = () => {
  const panel = $('panel');
  panel.hidden = !panel.hidden;
  capture = null;
  if (!panel.hidden) renderControls();
};
$('reset').onclick = () => {
  keys = { ...DEFAULT_KEYS }; turbo = { ...DEFAULT_TURBO }; padMap = { ...DEFAULT_PAD };
  capture = null; storeMaps(); renderControls();
};
$('close').onclick = () => { $('panel').hidden = true; capture = null; };
$('pause').onclick = () => togglePause();
$('save').onclick = () => {
  const frame = m._sim_frame_count();
  status(`saving frame ${frame}…`);
  saveResume().then(ok => { if (ok) status(`saved at frame ${frame}`); });
};
$('ssave').onclick = () => saveState(slot);
$('sload').onclick = () => loadState(slot);
$('slot').onchange = e => { slot = Number(e.target.value); };
$('hwreset').onclick = () => {
  if (!cur) return;
  resetPending = true;
  if (paused) togglePause();
  status('reset');
};
$('sprites').onclick = () => {
  spriteLimit = !spriteLimit;
  localStorage.setItem('gh-sprite-limit', spriteLimit ? '1' : '0');
  applySprites();
};
$('full').onclick = () => {
  if (document.fullscreenElement) document.exitFullscreen();
  else $('screen').requestFullscreen().catch(() => {});
};
document.addEventListener('visibilitychange', () => { if (document.hidden && cur) saveResume(); });

(async () => {
  try {
    m = await createGunHazard();
    const rom = new Uint8Array(await (await fetch('/game.sfc')).arrayBuffer());
    const p = m._sim_alloc(rom.length);   // kept: the framework points into it
    m.HEAPU8.set(rom, p);
    const rc = m._sim_init(p, rom.length, RATE);
    if (rc !== 0) throw new Error(`boot failed (${rc})`);
    applySprites();
    audioPtr = m._sim_alloc(4096 * 4);
    const resume = await (await fetch('/api/resume')).json();
    $('loading').textContent = resume
      ? `Last save: frame ${resume.frame} (${resume.saved}).` : 'No save yet.';
    $('new').hidden = false;
    $('new').onclick = () => {
      if (!resume || confirm('Start from the beginning? The next save replaces the current one.')) begin(null);
    };
    if (resume) { $('cont').hidden = false; $('cont').onclick = () => begin(resume); }
  } catch (e) {
    $('loading').textContent = `Failed to start: ${e.message}`;
  }
})();
