#!/usr/bin/env python3
"""Find the compiled routine that breaks a replay, by bisecting force_lle.

  tools/bisect_lle.py EDITION SESSION STOP_FRAME [--rom ROM] [--work DIR] [--extra-cfg FILE]

Runs from the repo root. EDITION is jp or agtp. The candidate list is every pc24 the
edition's current generation compiles (port/src/gen[-jp]/program_manifest.json, aot_eligible),
sorted, less the interrupt vector stubs (bank $00) and their tail-call targets: a compiled stub
jumping into a forced-LLE handler breaks at once (2026-12-23), a mix no real build has. Each probe
keeps everything compiled except a range of candidates, declared `force_lle` (appended to a copy of
the edition's cfg dir), builds gh-verify on that tree and replays SESSION to STOP_FRAME against its
checks. The range is halved while forcing it still fixes the replay; the last range left is the
culprit. Assumes one culprit (a second one shows up when the first is fixed). --extra-cfg appends
lines (declarations under test) to the probe cfg.
"""
import json
import os
import shutil
import subprocess
import sys

a = sys.argv[1:]
if len(a) < 3:
    sys.exit(__doc__)
ed, sess, stop = a[0], a[1], int(a[2])
sfx = "-jp" if ed == "jp" else ""
rom = a[a.index("--rom") + 1] if "--rom" in a else f"vanilla/{'gh-j' if ed == 'jp' else 'gh-agtp'}.sfc"
work = os.path.abspath(a[a.index("--work") + 1] if "--work" in a else os.path.join(os.environ.get("RECOMP_WORK", ".work"), f"gh-bis{sfx}"))
extra = open(a[a.index("--extra-cfg") + 1]).read() if "--extra-cfg" in a else ""
root = os.getcwd()
src_cfg = os.path.join(root, "port", "recomp-jp" if ed == "jp" else "recomp")
man = json.load(open(os.path.join(root, "port", "src", "gen" + sfx, "program_manifest.json")))
keep = set()
for v in man["nodes"].values():
    if v["key"]["pc24"] >> 16 == 0:
        keep.add(v["key"]["pc24"])
        keep.update(d["target"]["pc24"] for d in v["demands"] if d.get("target"))
cands = sorted({v["key"]["pc24"] for v in man["nodes"].values() if v["disposition"] == "aot_eligible"} - keep)

cfg = os.path.join(root, "port", f"bis-cfg{sfx}")      # inside the project: regen resolves paths there
gen = os.path.join(root, "port", "src", f"gen-bis{sfx}")
build = os.path.join(root, "web", f"build-bis{sfx}")
os.makedirs(work, exist_ok=True)
base00 = open(os.path.join(src_cfg, "bank00.cfg")).read()


def probe(lo, hi):
    """Force cands[lo:hi] LLE, compile the rest; True if the replay matches."""
    shutil.rmtree(cfg, ignore_errors=True)
    shutil.copytree(src_cfg, cfg, symlinks=False)
    with open(os.path.join(cfg, "bank00.cfg"), "w") as f:
        f.write(base00 + "\n" + extra + "\n# bisect_lle\n" + "".join(f"force_lle {p:06X}\n" for p in cands[lo:hi]))
    log = os.path.join(work, f"probe-{lo}-{hi}.log")
    with open(log, "w") as lf:
        r = subprocess.run(["bash", "port/tools/regen.sh", "--cfg-dir", cfg, "--rom", os.path.abspath(rom),
                            "--out-dir", gen], cwd=root, stdout=lf, stderr=subprocess.STDOUT)
        if r.returncode:
            sys.exit(f"regen failed, see {log}")
        subprocess.run(["cmake", "-S", "web", "-B", build, "-DCMAKE_BUILD_TYPE=Release", f"-DGH_EDITION={ed}",
                        f"-DGH_GEN_DIR_OVERRIDE={gen}"], cwd=root, stdout=lf, stderr=subprocess.STDOUT, check=True)
        subprocess.run(["cmake", "--build", build, "-j8", "--target", "gh-verify"], cwd=root, stdout=lf,
                       stderr=subprocess.STDOUT, check=True)
    out = subprocess.run([os.path.join(build, "gh-verify"), rom, sess], cwd=root, capture_output=True, text=True,
                         env=dict(os.environ, GH_STOP_FRAME=str(stop))).stdout.strip().splitlines()
    ok = bool(out) and " 0 mismatched" in out[-1]
    print(f"probe force [{lo}:{hi}] (${cands[lo]:06X}..${cands[hi - 1]:06X}): {'match' if ok else 'MISMATCH'}"
          f" | {out[-1] if out else '?'}", flush=True)
    return ok


print(f"{len(cands)} candidates ({len(keep)} vector stubs and targets kept compiled)", flush=True)
lo, hi = 0, len(cands)
if not probe(lo, hi):
    sys.exit("forcing every candidate does not fix it: look at the kept stubs/targets or the runtime")
while hi - lo > 1:
    mid = (lo + hi) // 2
    if probe(lo, mid):
        hi = mid
    elif probe(mid, hi):
        lo = mid
    else:
        sys.exit(f"neither half of [{lo}:{hi}] fixes it alone: more than one culprit in ${cands[lo]:06X}..${cands[hi - 1]:06X}")
print(f"culprit: ${cands[lo]:06X} (forcing it alone fixes the replay)")
