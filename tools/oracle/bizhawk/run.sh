#!/usr/bin/env bash
# Run BizHawk 2.9.1 headless (Xvfb) on a movie with tools/oracle/bizhawk/dump.lua (Linux; WSL works).
#   run.sh BIZHAWK_DIR WORKDIR DISPLAY_NUM TIMEOUT_S
# WORKDIR holds gh-j.sfc, movie.bk2, dump.lua and dump_params.lua. BizHawk refuses root with a modal
# "This EmuHawk is privileged" box (WSL here runs as root and / is not traversable by other users), so
# the box is dismissed with xdotool; nothing else is clicked.
set -u
BH=$1 W=$2 D=$3 T=${4:-3600}
Xvfb :$D -screen 0 1024x768x24 >/dev/null 2>&1 &
XPID=$!
sleep 2
export DISPLAY=:$D
export ALSOFT_DRIVERS=null          # no audio device in WSL (PipeWire context fails)
# Sound off, Dummy output (ESoundOutputMethod 3), OpenGL display (EDispMethod 0), SNES core BSNES (= bsnes v87,
# LibsnesCore; "BSNESv115+" is the other one); other fields default.
[ -f "$W/config.ini" ] || printf '{"LastWrittenFrom": "2.9.1", "SoundEnabled": false, "SoundOutputMethod": 3, "DispMethod": 0, "PreferredCores": {"SNES": "BSNES"}}\n' >"$W/config.ini"
( cd "$BH" && timeout "$T" ./EmuHawkMono.sh --mono-no-redirect --config="$W/config.ini" --movie="$W/movie.bk2" --lua="$W/dump.lua" \
    "$W/gh-j.sfc" >"$W/out/emuhawk.log" 2>&1 ) &
EPID=$!
for _ in $(seq 60); do
  sleep 1
  for w in $(xdotool search --name "This EmuHawk is privileged" 2>/dev/null); do
    xdotool key --window "$w" Return && echo "dismissed root box" >>"$W/out/emuhawk.log"
  done
  [ -f "$W/out/dump.log" ] && break
done
wait $EPID
RC=$?
kill $XPID 2>/dev/null
exit $RC
