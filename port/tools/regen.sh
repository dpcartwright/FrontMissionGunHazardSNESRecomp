#!/usr/bin/env sh
# Regenerate Front Mission Gun Hazard using its verified project recipe.
# recomp/generate.toml selects rom_identity.txt, the coverage seeds and the
# emission options. regen_project.py runs through deeprun.py: this title's
# call graph recurses past Python's default limit.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
ENGINE=${SNESRECOMP_ROOT:-$ROOT/snesrecomp}
[ -f "$ENGINE/tools/regen_project.py" ] || {
  echo "snesrecomp is not initialized; run tools/fetch-sources.sh" >&2
  exit 1
}
exec "${PYTHON:-python3}" "$ROOT/tools/deeprun.py" "$ENGINE/tools/regen_project.py" --project-root "$ROOT" "$@"
