#!/usr/bin/env python3
"""Re-time a TAS input for this port against the v087ref reference, slip by slip (from the repo root).

    v087_resync.py STATE.json [--until REF_FRAME] [--window 3000]

STATE.json (created by --init) holds the timeline being built:
    {"inputs": "path to a dense u16 pad-1 word file, one per port frame from frame 1",
     "off": 46,                 # port frame = reference frame + off, at the frontier
     "good_to": 72780,          # reference frame up to which the run is known identical
     "poke_add": "F:ADDR:DELTA,...", "allow_opposing": true,
     "edits": [{"at": port_frame, "insert": k}, ...]}   # k < 0 deletes
    v087_resync.py --init STATE.json SCRIPT OFF GOOD_TO POKES [--hdma-v087 PHASE]
        (SCRIPT: host input script; the work directory is STATE.json's directory)

Each round: a snapshot a little before the frontier, a run from it with low-WRAM records every 4
frames, compared with the reference at the current offset (stacks and $15BE masked). At the first
lasting divergence (reference frame F) it tries inserting / deleting k hold frames (k = +1, -1, +2,
-2, +3, -3, +4, -4) at the held-input positions in the 48 frames before F + off (then, if none
passes, from FWD frames after to BACK frames before; candidates run V087_JOBS at a time). Over the first
MIN_CLEAN reference frames after the slip, every difference left must be a 16-bit word whose
difference is constant (a counter the extra frames moved): those become poke_add corrections (at the
edit frame + k), and with them the run must stay identical for at least MIN_CLEAN frames past F. The
first candidate that passes is kept, and the frontier moves to the next lasting divergence.
ROM-derived data stays on the machine that runs it; the output is the edit list, pokes and frame numbers.
"""
import json
import os
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from bh_cmp import bh_records  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKROOT = os.environ.get("RECOMP_WORK", os.path.join(ROOT, ".work"))
REF = os.path.join(WORKROOT, "ref116", "v087-full-every4.bin")
VERIFY = os.environ.get("V087_VERIFY", f"{ROOT}/web/build-native-jp/gh-verify")
ROM = f"{ROOT}/vanilla/gh-j.sfc"
WORK = os.path.join(WORKROOT, "resync")
LEN = 8192
MIN_CLEAN = 400   # a fix must leave at least this many reference frames identical after the slip
FWD, BACK = 64, 160   # second-pass search range around F + off (port frames after / before)
JOBS = int(os.environ.get("V087_JOBS", "6"))   # candidates run in parallel

MASK = np.ones(LEN, bool)
MASK[0x15E0:0x1700] = False
MASK[0x1D00:0x2000] = False
MASK[0x15BE:0x15C0] = False

_ref = None


def ref():
    global _ref
    if _ref is None:
        fr, _, rows = bh_records(REF, LEN)
        _ref = ({int(f): i for i, f in enumerate(fr)}, rows)
    return _ref


def load_words(path):
    d = open(path, "rb").read()
    return list(struct.unpack(f"<{len(d) // 2}H", d))


def script_words(script, n):
    """The script as tools/script_to_session.py converts it (pad 1, one word a frame)."""
    d = f"{WORK}/init-sess"
    subprocess.run([sys.executable, f"{ROOT}/tools/script_to_session.py", script, d, "--frames", str(n)],
                   check=True, stdout=subprocess.DEVNULL)
    return load_words(f"{d}/inputs.bin")


HDMA = None  # set from the state's "hdma_v087" (phase) in main()


def write_session(d, words, pokes, opp):
    os.makedirs(d, exist_ok=True)
    open(f"{d}/inputs.bin", "wb").write(struct.pack(f"<{len(words)}H", *words))
    meta = {"start_frame": 0, "source": "v087_resync"}
    if pokes:
        meta["poke_add"] = pokes
    if opp:
        meta["allow_opposing"] = "1"
    if HDMA is not None:
        meta["hdma_v087"] = str(HDMA)
    json.dump(meta, open(f"{d}/meta.json", "w"))
    open(f"{d}/checks.txt", "w").close()


def run(words, pokes, opp, snap, stop, phase, tag, save=None):
    """Run from snapshot `snap` (or power-on) to port frame `stop`; returns the record file."""
    d = f"{WORK}/sess-{tag}"
    write_session(d, words, pokes, opp)
    out = f"{WORK}/rec-{tag}.bin"
    env = dict(os.environ, GH_DUMP_REC=out, GH_DUMP_REC_EVERY="4", GH_DUMP_REC_PHASE=str(phase),
               GH_STOP_FRAME=str(stop))
    if snap:
        env["GH_LOAD_SNAP"] = snap
        env["GH_DUMP_FROM"] = "0"
    if save:
        env["GH_SAVE_SNAP"] = f"{save[0]}:{save[1]}"
    subprocess.run([VERIFY, ROM, d], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out


def compare(rec, off, lo, hi):
    """Per reference frame in [lo, hi] (multiples of 4): (frame, differing-address array)."""
    idx, rows = ref()
    fb, _, rb = bh_records(rec, LEN)
    res = []
    for j, f in enumerate(fb):
        r = int(f) - off
        if r < lo or r > hi or r not in idx:
            continue
        d = np.nonzero((rows[idx[r]] != rb[j]) & MASK)[0]
        res.append((r, d, rows[idx[r]], rb[j]))
    return res


def first_lasting(res, need=12):
    run_start, n = None, 0
    for r, d, _, _ in res:
        if len(d):
            if n == 0:
                run_start = r
            n += 1
            if n >= need:
                return run_start
        else:
            n = 0
    return None


def counter_words(res):
    """If every difference is a 16-bit word with a constant (ref - ours) delta, return {addr: delta}."""
    # Bytes that differ on only a few samples are transient timing noise (scratch, task flags);
    # known-good runs show them too. Only persistent differences must be counters.
    count = {}
    for _, d, _, _ in res:
        for x in d:
            count[int(x)] = count.get(int(x), 0) + 1
    limit = max(2, len(res) // 5)
    diff = sorted(x for x, c in count.items() if c > limit)
    words = []
    for x in diff:
        if words and x == words[-1] + 1:
            continue  # the high byte of the word already taken
        words.append(x - 1 if (x - 1) in diff else x)
    deltas = {}
    for w in words:
        s = set()
        for r, d, a, b in res[len(res) // 4:]:  # after the slip has settled
            va = int(a[w]) | int(a[w + 1]) << 8
            vb = int(b[w]) | int(b[w + 1]) << 8
            s.add((va - vb) & 0xFFFF)
        if len(s) != 1:
            return None
        dl = s.pop()
        deltas[w] = dl - 0x10000 if dl >= 0x8000 else dl
    return {w: dl for w, dl in deltas.items() if dl}


def try_fix(words, st, snap, F, off, window, p, k, idx):
    """Candidate: k hold frames inserted (k < 0: deleted) at port frame p. Returns
    (p, k, words, poke_add, extra_pokes, good_to) if it passes, else None."""
    if k > 0:
        cand = words[:p] + [words[p - 1]] * k + words[p:]
    else:
        cand = words[:p] + words[p - k:]
    noff = off + k
    lo, hi = F - 40, F + window
    tag = f"try{idx}"
    rec = run(cand, st["poke_add"], st["allow_opposing"], snap, hi + noff, noff % 4, tag)
    post = [x for x in compare(rec, noff, lo, hi) if x[0] > (p - noff) + 8]
    if not post:
        return None
    early = [x for x in post if x[0] <= F + MIN_CLEAN]
    extra = {} if not any(len(x[1]) for x in early) else counter_words(early)
    if extra is None:
        extra = {}  # no constant-delta words: accept only if the differences are transient (below)
    if len(extra) > 4:
        return None
    pk = st["poke_add"]
    for w, dl in extra.items():
        pk += ("," if pk else "") + f"{p + k}:{w:X}:{dl}"
    if extra:
        rec = run(cand, pk, st["allow_opposing"], snap, hi + noff, noff % 4, tag)
        post = [x for x in compare(rec, noff, lo, hi) if x[0] > (p - noff) + 8]
    nxt = first_lasting(post)
    if nxt is not None and nxt < F + MIN_CLEAN:
        return None
    return p, k, cand, pk, extra, (nxt - 8) if nxt is not None else hi - 8


def main():
    global HDMA, WORK
    a = sys.argv[1:]
    if a and a[0] == "--init":
        st_path, script, off, good, pokes = a[1], a[2], int(a[3]), int(a[4]), a[5]
        WORK = os.path.dirname(os.path.abspath(st_path))
        os.makedirs(WORK, exist_ok=True)
        words = script_words(script, 455271 + 200)
        wpath = st_path.replace(".json", ".words")
        open(wpath, "wb").write(struct.pack(f"<{len(words)}H", *words))
        hd = a[a.index("--hdma-v087") + 1] if "--hdma-v087" in a else None
        json.dump({"inputs": wpath, "off": off, "good_to": good, "poke_add": pokes, "work": WORK,
                   "allow_opposing": True, "hdma_v087": hd, "edits": []}, open(st_path, "w"), indent=1)
        print(f"init: {len(words)} frames, off {off}, good to {good}")
        return
    st_path = a[0]
    until = int(a[a.index("--until") + 1]) if "--until" in a else 455000
    window = int(a[a.index("--window") + 1]) if "--window" in a else 3000
    st = json.load(open(st_path))
    HDMA = st.get("hdma_v087")
    WORK = st.get("work", WORK)
    os.makedirs(WORK, exist_ok=True)
    words = load_words(st["inputs"])
    while st["good_to"] < until:
        off, good = st["off"], st["good_to"]
        snap_ref = max(good - 400, 0)
        snap = f"{WORK}/snap-{snap_ref + off}.snap"
        if not os.path.exists(snap):
            # from the latest earlier snapshot (all edits so far lie before the frontier)
            have = sorted(int(n[5:-5]) for n in os.listdir(WORK) if n.startswith("snap-") and n.endswith(".snap"))
            base = max([h for h in have if h < snap_ref + off - 50], default=None)
            d = f"{WORK}/sess-mk"
            write_session(d, words, st["poke_add"], st["allow_opposing"])
            env = dict(os.environ, GH_STOP_FRAME=str(snap_ref + off), GH_SAVE_SNAP=f"{snap_ref + off}:{snap}")
            if base is not None:
                env["GH_LOAD_SNAP"] = f"{WORK}/snap-{base}.snap"
            subprocess.run([VERIFY, ROM, d], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        stop = good + window + off
        rec = run(words, st["poke_add"], st["allow_opposing"], snap, stop, off % 4, "probe")
        res = compare(rec, off, good, good + window)
        F = first_lasting(res)
        if F is None:
            st["good_to"] = good + window - 8
            json.dump(st, open(st_path, "w"), indent=1)
            print(f"in step to {st['good_to']} (off {off})", flush=True)
            continue
        print(f"lasting divergence at reference {F} (port {F + off})", flush=True)
        fixed = False
        # Pass 1: the 48 held frames before F (the usual slip). Pass 2, if that fails: FWD frames after
        # F too (the slip can land a few samples after the first lasting difference) and further back.
        for p_hi, p_lo in ((F + off, F + off - 48), (F + off + FWD, F + off - BACK)):
            cands = []
            for p in range(p_hi, p_lo, -1):
                if p_hi != F + off and F + off - 48 < p <= F + off:
                    continue  # pass 1 covered these
                for k in (1, -1, 2, -2, 3, -3, 4, -4):
                    if p - 2 < 0 or words[p - 1] != words[p - 2]:
                        continue  # only where the pad is held, so no press moves
                    if k < 0 and any(words[p - 1 + i] != words[p - 1] for i in range(-k)):
                        continue
                    cands.append((p, k))
            for i in range(0, len(cands), JOBS):
                batch = cands[i:i + JOBS]
                with ThreadPoolExecutor(JOBS) as ex:
                    results = list(ex.map(lambda a: try_fix(words, st, snap, F, off, window, *a[1], a[0]),
                                          enumerate(batch)))
                for r in results:
                    if r is None:
                        continue
                    p, k, cand, pk, extra, good_to = r
                    words = cand
                    open(st["inputs"], "wb").write(struct.pack(f"<{len(words)}H", *words))
                    st["off"], st["poke_add"] = off + k, pk
                    st["edits"].append({"at": p, "insert": k, "ref_divergence": F,
                                        "pokes": {f"{w:X}": dl for w, dl in extra.items()}})
                    st["good_to"] = good_to
                    json.dump(st, open(st_path, "w"), indent=1)
                    print(f"  fixed: insert {k} at port {p}, pokes {extra}, in step to {st['good_to']}", flush=True)
                    fixed = True
                    break
                if fixed:
                    break
            if fixed:
                break
        if not fixed:
            print(f"  no fix found at reference {F}; stopping", flush=True)
            return 3


if __name__ == "__main__":
    sys.exit(main() or 0)
