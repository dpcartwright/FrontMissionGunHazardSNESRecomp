#!/usr/bin/env bash
# Differential batch (from the repo root): both editions x 7 prefixes of the resynced TAS x 2 seeds, 15,000
# frames of tools/mksyn.py play after each prefix, 5 at a time. Needs web/build-seed[-jp] and
# web/build-native[-jp] (tools/difftest.sh). Prints one summary line per session.
cd "$(dirname "$0")/.." || exit 1
# The prefix is the re-timed TAS (corpus/inputs/tas3180m-recomp.script.txt, TESTING.md section 4);
# RS_SCRIPT overrides it, e.g. with a resync work directory's script.txt.
python3 tools/script_to_session.py "${RS_SCRIPT:-corpus/inputs/tas3180m-recomp.script.txt}" sess/tas-rs --frames 51500 >/dev/null
mkdir -p dt/jp dt/agtp
jobs=()
for ed in jp agtp; do
  sfx=$([ $ed = jp ] && echo -jp); rom=vanilla/$([ $ed = jp ] && echo gh-j || echo gh-agtp).sfc
  for p in 4000 12000 20000 28000 36000 44000 51000; do
    for seed in 1 2; do
      jobs+=("tools/difftest.sh web/build-seed$sfx/gh-verify web/build-native$sfx/gh-verify $rom sess/tas-rs dt/$ed $p $((p/1000*10+seed)) $((p+15000))")
    done
  done
done
printf '%s\n' "${jobs[@]}" | xargs -P 5 -I{} bash -c '{} | sed "s|^|$(echo {} | grep -o "dt/[a-z]*") |"' 
