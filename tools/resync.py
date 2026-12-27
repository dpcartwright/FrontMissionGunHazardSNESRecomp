#!/usr/bin/env python3
"""Re-time TAS 3180M for this port, using the TASVideos encode as ground truth.

  tools/resync.py WORKDIR [--start-script corpus/inputs/tas3180m.script.txt] [--max-iter N]
                          [--rollback AT]   (undo the shift edits at or after AT first)
                          [--nudge AT:D]    (move the press at AT by D frames first)
                          [--handoff]       (at STUCK, hand over to the AI player: tools/agentplay/handoff.py)

Runs from the repo root (needs port/build-jp, python3-numpy/pil, and the encode decoded
by tools/oracle/decode-ref.sh into $RECOMP_WORK/gh-ref/v128x80.rgb).

Why: the movie was made on BizHawk 1.11.6 (bsnes v087 core). Our timing follows it closely (in step to
frame 14,164 with no change) but not exactly: where a scene costs us a lag frame more or less, every
later input lands early or late and the run falls apart. The encode shows what each movie frame must
look like, so the drift is measurable: at the first frame where our picture matches the encode only
at an offset d, the inputs from the lag point on are shifted by -d (hold frames inserted when we are
behind, held frames removed when we are ahead). The candidate positions are the detection frame and
each input change between the last in-step frame and it; the one that keeps the run in step longest
wins. A run is cut into windows with save states (GH_SAVE_STATE_AT, port/src/game_rtl.c).

WORKDIR keeps everything: state.json (anchor frame, edits), states/, the current script. Rerunning the
command resumes. The resynced movie is WORKDIR/script.txt; tools/resync.py never edits corpus/.

Picture compare (tools/oracle/videoalign.py geometry): encode frame n = K - 1 + 120 for movie frame K;
the encode shows our lines 16..207 stretched to 224 (y_v = 1.17*y - 19); compared on encode rows
40..199 at half size, mean absolute error over RGB.
"""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_WORK = os.environ.get("RECOMP_WORK", ".work")
REF = os.environ.get("GH_REF", os.path.join(_WORK, "gh-ref", "vfr128x80.rgb"))      # stored (VFR) frames
REF_INDEX = os.environ.get("GH_REF_INDEX", os.path.join(_WORK, "gh-ref", "vfr-index.npy"))  # encode frame -> stored frame
LEAD = 120                      # encode frames before movie frame 1
D = 24                          # offset search range (frames)
W = 1800                        # window length
LOOKBACK = 400                  # frames before a stuck desync searched for a mistimed press
MAX_PRESSES = 24                # at most this many input changes (latest first) tried there
ACCEPT = 300                    # a fix must keep the run in step this many frames past the desync
PARTIAL = 100                   # ... or, best press move of a finished search, this many
NAMES = ["B", "Y", "SELECT", "START", "UP", "DOWN", "LEFT", "RIGHT", "A", "X", "L", "R"]
BIT = {n: 1 << i for i, n in enumerate(NAMES)}

_stored = np.memmap(REF, dtype=np.uint8, mode="r").reshape(-1, 80, 128, 3)
_index = np.load(REF_INDEX)


class _Ref:
    """Encode frames at the movie's rate. The encode is variable-rate (repeated frames merged,
    millisecond timestamps); tools/oracle/decode-ref.sh fits its exact rate (60.098474 fps) so each
    stored frame lands within 0.035 of a frame index, and repeats are restored from the index."""
    def __len__(self):
        return len(_index)

    def __getitem__(self, k):
        return _stored[_index[k]]


ref = _Ref()
VY = np.clip(((np.arange(40, 200) + 19) / 1.17).round().astype(int), 0, 223)


# ---- input movie ---------------------------------------------------------------------------
def parse_script(path):
    ev = {0: [], 1: []}
    for line in open(path):
        line = line.split("#")[0].strip()
        if not line:
            continue
        f, rest = line.split(None, 1)
        pad = 0
        if rest[:2] == "2:":
            pad, rest = 1, rest[2:]
        m = 0 if rest.strip() == "-" else sum(BIT[n] for n in rest.strip().split("+"))
        ev[pad].append((int(f), m))
    n = max(f for p in ev.values() for f, _ in p) + 1
    pads = np.zeros((2, n + 1), dtype=np.uint16)   # index = movie frame (1-based), [0] unused
    for p in (0, 1):
        cur, last = 0, 1
        for f, m in sorted(ev[p]):
            pads[p, last:f] = cur
            cur, last = m, f
        pads[p, last:] = cur
    return pads


def names(m):
    return "+".join(n for n in NAMES if m & BIT[n]) or "-"


def write_script(pads, path, first=1, rebase=0):
    """Change points from movie frame `first` on, frame numbers minus `rebase`."""
    out = []
    for p in (0, 1):
        pre = "" if p == 0 else "2:"
        prev = None
        for f in range(first, pads.shape[1]):
            m = int(pads[p, f])
            if m != prev:
                out.append((f - rebase, f"{f - rebase} {pre}{names(m)}"))
                prev = m
    out.sort(key=lambda t: t[0])
    with open(path, "w") as fh:
        fh.write("\n".join(s for _, s in out) + "\n")


def shift(pads, at, d):
    """d > 0: insert d frames holding the state of frame at-1 before frame `at` (later inputs
    move d frames later). d < 0: drop frames at..at-d-1 (later inputs move earlier)."""
    if d > 0:
        hold = np.repeat(pads[:, at - 1:at], d, axis=1)
        return np.concatenate([pads[:, :at], hold, pads[:, at:]], axis=1)
    return np.concatenate([pads[:, :at], pads[:, at - d:]], axis=1)


def nudge(pads, at, d):
    """Move the input change at frame `at` by d frames (d > 0 later, d < 0 earlier) and leave the
    timeline after the next hold stretch untouched: the d frames are taken from (or given back to)
    the first later stretch that repeats its predecessor for |d| frames. None if there is none."""
    n = pads.shape[1]
    k = abs(d)
    if d < 0 and (at - k < 1 or (pads[:, at - k:at] != pads[:, at - k - 1:at - k]).any()):
        return None                     # the frames before the change are not a plain hold
    lo = at + 1 if d < 0 else at + 1
    for q in range(lo + 1, n - k):
        if (pads[:, q:q + k] == pads[:, q - 1:q]).all():
            break
    else:
        return None
    if d > 0:   # insert k holds before `at`, drop k hold frames at q (q is shifted by k)
        p = np.concatenate([pads[:, :at], np.repeat(pads[:, at - 1:at], k, axis=1), pads[:, at:]], axis=1)
        return np.concatenate([p[:, :q + k], p[:, q + 2 * k:]], axis=1)
    p = np.concatenate([pads[:, :at - k], pads[:, at:]], axis=1)    # drop k holds before `at`
    q -= k
    return np.concatenate([p[:, :q], np.repeat(p[:, q - 1:q], k, axis=1), p[:, q:]], axis=1)


# ---- running the port ------------------------------------------------------------------------
def run(work, anchor, state, pads, frames, capture=True, save_at=None, tag="w"):
    """Run movie frames anchor+1 .. anchor+frames from `state` (None = power-on). Captures land in
    work/tag/cap as frame_<rel>.png. With save_at, the run stops after save_at frames and writes
    work/states/<anchor+save_at>.state."""
    d = os.path.join(work, tag)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    script = os.path.join(d, "script.txt")
    write_script(pads, script, first=anchor + 1, rebase=anchor)
    args = [os.path.join(ROOT, "tools/run-headless.sh"), "jp", d, "--input-script", script,
            "--capture-size", "256x224", "--capture-out", "cap"]
    if state:
        args += ["--load-state", state]
    env = dict(os.environ)
    if save_at:
        # the hook exits after frame save_at; captures cover 1..save_at-1
        os.makedirs(os.path.join(work, "states"), exist_ok=True)
        env["GH_SAVE_STATE_AT"] = f"{save_at}:{os.path.join(work, 'states', f'{anchor + save_at}.state')}"
        args += ["--capture-from", "1", "--capture-to", str(save_at)]
    elif capture:
        args += ["--capture-from", "1", "--capture-to", str(frames), "--exit-at-frame", str(frames)]
    subprocess.run(args, check=False, env=env)
    return os.path.join(d, "cap")


def ours(cap, rel):
    a = np.asarray(Image.open(os.path.join(cap, f"frame_{rel:06d}.png")).convert("RGB"), dtype=np.float32)
    a = a[VY]                                       # 160 x 256 in encode geometry
    return a.reshape(80, 2, 128, 2, 3).mean(axis=(1, 3))


def vframe(K, edits):
    """Encode frame for frame K of the edited movie: every edit at or before K moved the movie
    timeline by its shift (inserted hold frames have no counterpart in the encode)."""
    return K - 1 + LEAD - sum(e["shift"] for e in edits if K >= e["at"])


def classify(cap, anchor, frames, edits):
    """Per movie frame K: (K, err at offset 0, best offset, best err, motion)."""
    rows = []
    for rel in range(1, frames + 1):
        K = anchor + rel
        c = vframe(K, edits)
        if c + D >= len(ref):
            break
        o = ours(cap, rel)
        v = ref[c - D:c + D + 1].astype(np.float32)
        e = np.abs(v - o).mean(axis=(1, 2, 3))
        motion = float(np.abs(v - v[D]).mean(axis=(1, 2, 3)).max())
        b = int(np.argmin(e))
        rows.append((K, float(e[D]), b - D, float(e[b]), motion))
    return rows


def first_desync(rows, run_len=6):
    """First frame of a run of `run_len` frames where offset 0 is clearly worse than the best
    offset (and the scene moves), or of a LOST stretch (see below). Returns (K, offset,
    last_in_step_K) or None; offset 0 means lost (no offset matches)."""
    lost = first_lost(rows)
    hit = _first_offset_desync(rows, run_len)
    if lost and (not hit or lost[0] < hit[0]):
        return lost
    return hit


def first_lost(rows, span=25, need=20, level=12.0):
    """Game state apart with the picture still roughly aligned (51,600: our run fought an enemy
    the encode never had, error ~20 at every offset, the best offset noise): `need` of `span`
    consecutive frames with err0 > level and no better offset by a clear margin. Returns
    (first such frame, 0, last frame before it with err0 <= level/2)."""
    last_ok = None
    for i in range(len(rows)):
        K, e0 = rows[i][0], rows[i][1]
        if e0 <= level / 2:
            last_ok = K
        w = rows[i:i + span]
        if len(w) == span and e0 > level and sum(1 for r in w if r[1] > level) >= need:
            return K, 0, last_ok
    return None


def _first_offset_desync(rows, run_len):
    last_ok, streak = None, []
    for K, e0, d, eb, motion in rows:
        moving = motion > 4.0
        # In step, offset 0 is the best match outright (e0 == eb). Static stretches tie (e0 == eb at
        # an arbitrary d), so any margin is signal; 0.15 is above the decode/colour noise measured at
        # 14,182-14,200 (a 2-frame lag on scrolling text: margins 0.2-0.3).
        if d != 0 and moving and e0 > eb + 0.15 and (not streak or streak[-1][1] == d):
            streak.append((K, d))
            if len(streak) >= run_len:
                ds = [x for _, x in streak]
                return streak[0][0], max(set(ds), key=ds.count), last_ok
        else:
            if moving and e0 <= eb:
                last_ok = K
            streak = [(K, d)] if (d != 0 and moving and e0 > eb + 0.15) else []
    return None


def summary(rows):
    big = [r for r in rows if r[1] > 25 and r[4] > 4]
    return f"frames {rows[0][0]}..{rows[-1][0]}, median err0 {np.median([r[1] for r in rows]):.1f}, " \
           f"{len(big)} frames with err0>25"


# ---- driver ----------------------------------------------------------------------------------
def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    work = os.path.abspath(a[0])
    os.makedirs(work, exist_ok=True)
    sp = os.path.join(work, "state.json")
    max_iter = int(a[a.index("--max-iter") + 1]) if "--max-iter" in a else 10 ** 9
    if os.path.exists(sp):
        st = json.load(open(sp))
        pads = parse_script(os.path.join(work, "script.txt"))
    else:
        src = a[a.index("--start-script") + 1] if "--start-script" in a else \
            os.path.join(ROOT, "corpus/inputs/tas3180m.script.txt")
        pads = parse_script(src)
        st = {"anchor": 0, "state": None, "edits": [], "log": []}
        write_script(pads, os.path.join(work, "script.txt"))

    def save():
        write_script(pads, os.path.join(work, "script.txt"))
        json.dump(st, open(sp, "w"), indent=1)

    if "--rollback" in a:
        # Undo every edit at or after AT (newest first) and resume from the latest save state
        # before AT: earlier states were made with the unchanged script before it.
        at = int(a[a.index("--rollback") + 1])
        for e in sorted([e for e in st["edits"] if e["at"] >= at], key=lambda e: -e["at"]):
            if e.get("nudge"):
                sys.exit(f"--rollback cannot undo the press move at {e['at']}")
            pads = shift(pads, e["at"], -e["shift"]) if e["shift"] < 0 else \
                np.concatenate([pads[:, :e["at"]], pads[:, e["at"] + e["shift"]:]], axis=1)
            st["edits"].remove(e)
        B = max([0] + [int(x.split(".")[0]) for x in os.listdir(os.path.join(work, "states"))
                       if x.endswith(".state") and int(x.split(".")[0]) < at])
        st["anchor"], st["state"] = B, (os.path.join(work, "states", f"{B}.state") if B else None)
        st["log"].append(f"rollback to {at}: anchor -> {B}")
        print(st["log"][-1], flush=True)
        save()

    if "--nudge" in a:
        # Apply a press move found by hand (tools/oracle/rs_try.py) and resume from the latest save
        # state before it.
        at, dd = map(int, a[a.index("--nudge") + 1].split(":"))
        moved = nudge(pads, at, dd)
        if moved is None:
            sys.exit(f"cannot move the press at {at} by {dd:+d}")
        pads = moved
        st["edits"].append({"at": at, "shift": 0, "nudge": dd, "detected": at})
        B = max([0] + [int(x.split(".")[0]) for x in os.listdir(os.path.join(work, "states"))
                       if x.endswith(".state") and int(x.split(".")[0]) < at - abs(dd)
                       and int(x.split(".")[0]) <= st["anchor"]])
        st["anchor"], st["state"] = B, (os.path.join(work, "states", f"{B}.state") if B else None)
        st["log"].append(f"edit: move press at {at} by {dd:+d} (by hand); anchor -> {B}")
        print(st["log"][-1], flush=True)
        save()

    def log(msg):
        print(msg, flush=True)
        st["log"].append(msg)

    def end():  # last movie frame the encode covers (offset search included)
        return len(ref) - D - 1 - LEAD + 1 + sum(e["shift"] for e in st["edits"])
    for _ in range(max_iter):
        A, S = st["anchor"], st["state"]
        if A + 60 >= min(end(), pads.shape[1] - 1):
            log(f"done at {A}")
            break
        n = min(W, end() - A, pads.shape[1] - 1 - A)
        adv = n - 60
        cap = run(work, A, S, pads, n, save_at=adv)
        rows = classify(cap, A, adv - 1, st["edits"])
        hit = first_desync(rows)
        if not hit:
            # in step through the window: the state written at its end is the new anchor
            st["anchor"], st["state"] = A + adv, os.path.join(work, "states", f"{A + adv}.state")
            log(f"in step {A + 1}..{A + adv - 1} ({summary(rows)}); anchor -> {A + adv}")
            save()
            continue
        F, d, ok = hit
        lo = ok or A + 1
        changes = [f for f in range(lo + 1, F + 1) if (pads[:, f] != pads[:, f - 1]).any()]
        cands = ([F] + sorted(set(changes), reverse=True) + [lo + 1]) if d else []
        if not d:
            log(f"  LOST at {F} (no offset matches; last clean frame {ok})")
        seen, best = set(), (F, None, None)
        for P in cands:
            if P in seen or P <= A:
                continue
            seen.add(P)
            trial = shift(pads, P, -d)
            tedits = st["edits"] + [{"at": P, "shift": -d}]
            span = min(F - A + 900, end() - A, trial.shape[1] - 1 - A)
            h = first_desync(classify(run(work, A, S, trial, span, tag="t"), A, span, tedits))
            reach = h[0] if h else A + span + 1
            log(f"  desync at {F} offset {d:+d} (last in step {ok}); try shift {-d:+d} at {P}: "
                f"in step to {reach - 1}")
            if reach > best[0]:
                best = (reach, P, trial)
            if not h:
                break
        if best[0] <= F + ACCEPT:
            # No timeline shift helps: the picture is out of step because the game state differs,
            # e.g. a press that landed a frame off on a transition (a run toggle dropped during a
            # fade-in at 29,305 left the player short of a trigger 130 frames later). Try moving
            # single presses in the frames before the desync, from the latest save state before them.
            fix, best_move = None, None
            changes = [f for f in range(F, max(F - LOOKBACK, 2), -1) if (pads[:, f] != pads[:, f - 1]).any()]
            changes = changes[:MAX_PRESSES]
            for P in changes:
                for dd in (1, -1, 2, -2, 4):
                    trial = nudge(pads, P, dd)
                    if trial is None:
                        continue
                    B = max([0] + [int(x.split(".")[0]) for x in os.listdir(os.path.join(work, "states"))
                                   if x.endswith(".state") and int(x.split(".")[0]) < P - abs(dd)
                                   and int(x.split(".")[0]) <= A])
                    BS = os.path.join(work, "states", f"{B}.state") if B else None
                    span = min(F - B + 900, end() - B, trial.shape[1] - 1 - B)
                    h = first_desync(classify(run(work, B, BS, trial, span, tag="t"), B, span, st["edits"]))
                    reach = h[0] if h else B + span + 1
                    log(f"  STUCK at {F}: try moving the press at {P} by {dd:+d} (from {B}): in step to {reach - 1}")
                    if reach > F + ACCEPT:
                        fix = (P, dd, B, BS, trial, reach)
                        break
                    if reach > F + PARTIAL and (best_move is None or reach > best_move[5]):
                        best_move = (P, dd, B, BS, trial, reach)
                if fix:
                    break
            if not fix and best_move:
                # Nothing held 300 frames, but one move got well past the desync: take it, the next
                # desync is a separate problem (51,522 +1 got 51,590 to 51,873, 2026-12-23).
                fix = best_move
            if not fix:
                log(f"STUCK at {F} (offset {d:+d}); no shift position or press move helps "
                    f"(the last {len(changes)} input changes tried)")
                save()
                if "--handoff" in a:
                    # The agent plays from the last good point to a stable one and its inputs are
                    # grafted in (tools/agentplay/handoff.py); its exit code is ours (0 grafted, 3 not).
                    log(f"handing off to the agent at {F}")
                    save()
                    sys.exit(subprocess.run([sys.executable, os.path.join(ROOT, "tools/agentplay/handoff.py"), work,
                                             "--stuck", str(F), "--find-resume"]).returncode)
                sys.exit(3)
            P, dd, B, BS, pads, reach = fix
            st["edits"].append({"at": P, "shift": 0, "nudge": dd, "detected": F})
            st["anchor"], st["state"] = B, BS
            log(f"edit: move press at {P} by {dd:+d} (detected {F}), in step to {reach - 1}; anchor -> {B}")
            save()
            continue
        reach, P, pads = best
        st["edits"].append({"at": P, "shift": -d, "detected": F})
        log(f"edit: shift {-d:+d} at {P} (detected {F}), in step to {reach - 1}")
        save()


if __name__ == "__main__":
    main()
