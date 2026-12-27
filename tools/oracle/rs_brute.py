#!/usr/bin/env python3
"""Brute-force search past a resync stop (from the repo root):

  tools/oracle/rs_brute.py WORKDIR ANCHOR END SCORE_FROM [--jobs N] [--out results.jsonl] CAND...

Every candidate is a list of edits applied to WORKDIR/script.txt; each is run from
WORKDIR/states/ANCHOR.state to frame END, captured only from SCORE_FROM on (cheap), and scored by
resync's own detector: the first desync (or LOST) frame against the TASVideos encode. Results are
appended to --out as JSON lines and the best are printed. Candidate specs:

  replace:AT:LO:HI[:STEP]   undo the recorded shift edit at AT and re-apply the same shift at every
                           input change in LO..HI (and every STEP frames, default 0 = changes only)
  nudge:LO:HI:D1,D2,...    move each input change in LO..HI by each D (resync.nudge)
  insert:AT:D1,D2,...|A-B  insert (D>0) or drop (D<0) |D| hold frames at AT: moves the game's
                           frame-count phase (spawn timers) for everything after AT
  shift:LO:HI:D1,...       insert (D>0) or drop (D<0) |D| hold frames at each input change in LO..HI
                           and give them back at END-1 (so later timing is unchanged)
  poke:AT:ADDR:A-B|D1,...  add D to the 16-bit WRAM word ADDR (hex) at movie frame AT
                           (GH_POKE_ADD, desktop build): moves a game timer's phase
  base                     the script as it is

Trials run in WORKDIR/b<N>/ (removed afterwards). Nothing in WORKDIR's state.json or script.txt is
changed: apply a winner with tools/resync.py --nudge / by hand, then resume tools/resync.py.
"""
import json
import os
import shutil
import sys
from multiprocessing import Pool

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402
import resync as r  # noqa: E402

G = {}


def changes(pads, lo, hi):
    return [f for f in range(max(lo, 1), min(hi, pads.shape[1] - 1) + 1)
            if (pads[:, f] != pads[:, f - 1]).any()]


def undo(pads, edits, at):
    e = next(e for e in edits if e["at"] == at)
    if e.get("nudge"):
        sys.exit("replace: only shift edits can be undone (nudge at %d)" % at)
    s = e["shift"]
    pads = r.shift(pads, at, -s) if s < 0 else np.concatenate([pads[:, :at], pads[:, at + s:]], axis=1)
    return pads, [x for x in edits if x is not e], s


def candidates(pads, edits, specs, end):
    out = []
    for spec in specs:
        p = spec.split(":")
        if p[0] == "base":
            out.append(("base", pads, edits))
        elif p[0] == "replace":
            at, lo, hi = int(p[1]), int(p[2]), int(p[3])
            step = int(p[4]) if len(p) > 4 else 0
            base, rest, s = undo(pads, edits, at)
            pos = set(changes(base, lo, hi)) | (set(range(lo, hi + 1, step)) if step else set())
            for q in sorted(pos):
                out.append((f"replace {at}->{q} ({s:+d})", r.shift(base, q, s), rest + [{"at": q, "shift": s}]))
        elif p[0] == "nudge":
            lo, hi = int(p[1]), int(p[2])
            for f in changes(pads, lo, hi):
                for d in map(int, p[3].split(",")):
                    n = r.nudge(pads, f, d)
                    if n is not None:
                        out.append((f"nudge {f} {d:+d}", n, edits))
        elif p[0] == "poke":
            at, addr = int(p[1]), p[2]
            if "," not in p[3] and "-" in p[3].lstrip("-"):
                a0, a1 = p[3].lstrip("-").split("-", 1)
                ds = range(int("-" + a0 if p[3][0] == "-" else a0), int(a1) + 1)
            else:
                ds = map(int, p[3].split(","))
            for d in ds:
                out.append((f"poke {at} {addr} {d:+d}", pads, edits, (at, addr, d)))
        elif p[0] == "insert":
            at = int(p[1])
            if "," not in p[2] and "-" in p[2].lstrip("-"):
                a0, a1 = p[2].lstrip("-").split("-", 1)
                ds = range(int(p[2][0] == "-" and "-" + a0 or a0), int(a1) + 1)
            else:
                ds = map(int, p[2].split(","))
            for d in ds:
                if d:
                    out.append((f"insert {at} {d:+d}", r.shift(pads, at, d), edits + [{"at": at, "shift": d}]))
        elif p[0] == "shift":
            lo, hi = int(p[1]), int(p[2])
            for f in changes(pads, lo, hi):
                for d in map(int, p[3].split(",")):
                    n = r.shift(r.shift(pads, f, d), end - 1 + d, -d) if d > 0 else \
                        r.shift(r.shift(pads, f, d), end - 1 + d, -d)
                    out.append((f"window {f} {d:+d}", n, edits + [{"at": f, "shift": d}, {"at": end - 1 + d, "shift": -d}]))
        else:
            sys.exit("unknown candidate " + spec)
    return out


def trial(job):
    i, name, pads, edits, poke = job
    work, anchor, end, s0 = G["work"], G["anchor"], G["end"], G["from"]
    tag = f"b{i % 64}_{os.getpid()}"
    d = os.path.join(work, tag)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    script = os.path.join(d, "script.txt")
    r.write_script(pads, script, first=anchor + 1, rebase=anchor)
    frames = end - anchor
    args = [os.path.join(r.ROOT, "tools/run-headless.sh"), "jp", d, "--input-script", script,
            "--load-state", os.path.join(work, "states", f"{anchor}.state"),
            "--capture-size", "256x224", "--capture-out", "cap",
            "--capture-from", str(s0 - anchor), "--capture-to", str(frames), "--exit-at-frame", str(frames)]
    import subprocess
    env = dict(os.environ)
    if poke:
        env["GH_POKE_ADD"] = f"{poke[0] - anchor}:{poke[1]}:{poke[2]}"
    subprocess.run(args, check=False, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cap = os.path.join(d, "cap")
    rows = []
    for K in range(s0, end + 1):
        c = r.vframe(K, edits)
        if c + r.D >= len(r.ref) or not os.path.exists(os.path.join(cap, f"frame_{K - anchor:06d}.png")):
            break
        o = r.ours(cap, K - anchor)
        v = r.ref[c - r.D:c + r.D + 1].astype(np.float32)
        e = np.abs(v - o).mean(axis=(1, 2, 3))
        b = int(np.argmin(e))
        rows.append((K, float(e[r.D]), b - r.D, float(e[b]), float(np.abs(v - v[r.D]).mean(axis=(1, 2, 3)).max())))
    shutil.rmtree(d, ignore_errors=True)
    if not rows:
        return {"name": name, "error": "no frames"}
    ds = r.first_desync(rows)
    in_step = (ds[0] - 1) if ds else rows[-1][0]
    return {"name": name, "in_step_to": in_step, "desync": ds, "edits": edits[-3:]}


def main():
    a = sys.argv[1:]
    jobs, out = 6, None
    if "--jobs" in a:
        i = a.index("--jobs"); jobs = int(a[i + 1]); del a[i:i + 2]
    if "--out" in a:
        i = a.index("--out"); out = a[i + 1]; del a[i:i + 2]
    work, anchor, end, s0 = a[0], int(a[1]), int(a[2]), int(a[3])
    st = json.load(open(os.path.join(work, "state.json")))
    pads = r.parse_script(os.path.join(work, "script.txt"))
    cands = candidates(pads, list(st["edits"]), a[4:], end)
    print(f"{len(cands)} candidates, {jobs} jobs, frames {anchor}..{end}, scored from {s0}", flush=True)
    G.update(work=work, anchor=anchor, end=end, **{"from": s0})
    best = []
    with Pool(jobs) as pool:
        for res in pool.imap_unordered(trial, [(i, c[0], c[1], c[2], c[3] if len(c) > 3 else None) for i, c in enumerate(cands)]):
            print(json.dumps(res), flush=True)
            if out:
                with open(out, "a") as fh:
                    fh.write(json.dumps(res) + "\n")
            best.append(res)
    best.sort(key=lambda x: -x.get("in_step_to", 0))
    print("BEST:")
    for b in best[:10]:
        print(" ", b["name"], b.get("in_step_to"), b.get("desync"))


if __name__ == "__main__":
    main()
