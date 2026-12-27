#!/usr/bin/env bash
# Extra capture sessions (from the repo root), after a capture round on the TAS:
#   AGTP c3: the TAS played on the AGTP image (off course, still real play), the 14 AGTP random-play
#            difftest sessions, the owner's session and the first e2e session (web/build-native).
#   JP s2:   the two bot sessions (web/build-native-jp).
set -uo pipefail
cd "$(dirname "$0")/../.." || exit 1
tools/capture-batch.sh agtp c3 sess/tas-rs $(ls -d dt/agtp/syn-* | grep -v '\.') sess/owner/* sess/e2e2/20261223-151444-f8f72d
tools/capture-batch.sh jp s2 sess/bot0 sess/bot1
echo DONE
