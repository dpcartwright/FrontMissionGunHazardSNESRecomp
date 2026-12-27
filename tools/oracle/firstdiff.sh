#!/usr/bin/env bash
# First frame where a candidate verifier's state leaves the reference's, and which bytes differ.
#
#   tools/oracle/firstdiff.sh REF_VERIFY CAND_VERIFY ROM SESSION F0 F1 OUTDIR
#
# Both replay SESSION from power-on and dump state (web/src/sim.c sim_dump: WRAM 128 KiB, CGRAM,
# OAM, high OAM, VRAM) after every frame F0..F1. Prints the first frame whose dumps differ and the
# differing WRAM addresses (7E:/7F:) with both values, or the other regions' byte counts.
# GH_FD_COMPARE_ONLY=1 compares the dumps already in OUTDIR.
set -euo pipefail
ref=$1 cand=$2 rom=$3 sess=$4 f0=$5 f1=$6 out=$7
if [ "${GH_FD_COMPARE_ONLY:-0}" = 0 ]; then
mkdir -p "$out/ref" "$out/cand"
for t in ref cand; do
  bin=$ref; [ $t = cand ] && bin=$cand
  GH_DUMP_EVERY=1 GH_DUMP_FROM=$f0 GH_DUMP_PATH="$out/$t/d" GH_STOP_FRAME=$f1 \
    "$bin" "$rom" "$sess" > "$out/$t.log" 2>&1 &
done
wait
fi
python3 - "$out" "$f0" "$f1" <<'PY'
import sys, os
out, f0, f1 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
regions = [("wram", 0x20000), ("cgram", 512), ("oam", 512), ("highoam", 32)]
for f in range(f0, f1 + 1):
    a = open(os.path.join(out, "ref", f"d.{f:07d}"), "rb").read()
    b = open(os.path.join(out, "cand", f"d.{f:07d}"), "rb").read()
    if a == b:
        continue
    print(f"first differing frame {f}")
    off = 0
    for name, n in regions + [("vram", len(a) - sum(x for _, x in regions))]:
        d = [i for i in range(n) if a[off + i] != b[off + i]]
        if d and name == "wram":
            for i in d[:48]:
                print(f"  {0x7E0000 + i:06X}: ref {a[off + i]:02X} cand {b[off + i]:02X}")
            if len(d) > 48:
                print(f"  ... {len(d)} WRAM bytes differ")
        elif d:
            print(f"  {name}: {len(d)} bytes differ (first at {d[0]:#x})")
        off += n
    break
else:
    print(f"no difference in frames {f0}..{f1}")
PY
