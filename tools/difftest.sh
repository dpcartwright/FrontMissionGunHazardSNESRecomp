#!/usr/bin/env bash
# Differential test: the interpreter-only build is the reference, a compiled
# build must reproduce its checkpoint hashes on input nobody has recorded.
#
#   tools/difftest.sh REF_VERIFY CAND_VERIFY ROM PREFIX_SESSION OUTDIR PREFIX_FRAMES SEED FRAMES
#
# REF_VERIFY: gh-verify built on the seed tree (vectors only, everything
# interpreted): port/tools/regen.sh [--cfg-dir recomp-jp] --no-default-profiles
# --out-dir src/gen-seed[-jp], then web/ with -DGH_GEN_DIR_OVERRIDE=that dir.
# CAND_VERIFY: the build under test. PREFIX_SESSION is a TAS session
# (tools/script_to_session.py); its first PREFIX_FRAMES frames put the game
# where the movie is then, and tools/mksyn.py plays on from there with SEED.
# Prints the candidate's summary line; "0 mismatched" passes.
set -euo pipefail
ref=$1 cand=$2 rom=$3 prefix=$4 out=$5 npre=$6 seed=$7 frames=$8
here=$(cd "$(dirname "$0")" && pwd)
s=$out/syn-$npre-$seed
python3 "$here/mksyn.py" "$prefix" "$s" "$npre" "$frames" "$seed"
GH_WRITE_CHECKS="$s/checks.tmp" "$ref" "$rom" "$s" > "$s.ref.log" 2>&1
mv "$s/checks.tmp" "$s/checks.txt"
rc=0
"$cand" "$rom" "$s" > "$s.cand.log" 2>&1 || rc=$?
echo "prefix=$npre seed=$seed $(tail -n 1 "$s.cand.log")"
exit $rc
