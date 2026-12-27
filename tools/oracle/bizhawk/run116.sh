#!/usr/bin/env bash
# BizHawk 1.11.6 (movie 3180M's own emulator, core libsneshawk-32-compatibility) headless under Wine
# + Xvfb on Linux (WSL works), playing a movie with dump116.lua. docs/research/09-bizhawk-reference.md.
#
#   run116.sh setup                      one-time: Wine prefix $RECOMP_WORK/wp (default .work/wp), wine-mono 8.1.0, BizHawk zip
#   run116.sh run MOVIE FROM TO EVERY LEN OUTFILE [TIMEOUT_S]
#     env BH_SAVE=NAME saves a state at TO, BH_LOAD=NAME resumes from it (C:\bh116\work\NAME.State),
#     so a long reference can run in parts under a 2-hour job limit
#
# Needs (apt, i386 enabled): wine wine32:i386 wine64 fonts-wine fonts-liberation libgl1:i386
# libgl1-mesa-dri:i386 libglx-mesa0:i386 xvfb. What it took (each was a crash or a modal box):
# OpenTK needs a display device (none in a Windows ssh session, hence Wine), Mesa GLX on Xvfb, Wine's
# fonts (GenericSansSerif), DispMethod GdiPlus (the D3D9 shaders do not compile under Wine), Dummy
# sound (DirectSound has no driver). 1.11.6 has no --lua switch: the Lua console and the most recent
# script are auto-loaded from config.ini (CommonToolSettings / RecentLua).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../../.." && pwd)"
WORK=${RECOMP_WORK:-$ROOT/.work}
export WINEPREFIX=${WINEPREFIX:-$WORK/wp} WINEDEBUG=-all ALSOFT_DRIVERS=null LIBGL_ALWAYS_SOFTWARE=1
B=$WINEPREFIX/drive_c/bh116
DISP=${BH_DISPLAY:-95}
export DISPLAY=:$DISP

xvfb() { pgrep -f "Xvfb :$DISP" >/dev/null || { Xvfb ":$DISP" -screen 0 1024x768x24 +extension GLX >/dev/null 2>&1 & sleep 2; }; }

case "${1:-}" in
  setup)
    mkdir -p "$WORK/dl" && cd "$WORK/dl"
    [ -f BizHawk-1.11.6.zip ] || curl -sSLf -o BizHawk-1.11.6.zip \
      https://github.com/TASEmulators/BizHawk/releases/download/1.11.6/BizHawk-1.11.6.zip
    [ -f wine-mono-8.1.0-x86.msi ] || curl -sSLf -o wine-mono-8.1.0-x86.msi \
      https://dl.winehq.org/wine/wine-mono/8.1.0/wine-mono-8.1.0-x86.msi
    echo "4eecb4b06fa0a07283e1aa9f79e7179a4a3d2a282b9b0ae957398a2089652ca9  BizHawk-1.11.6.zip" | sha256sum -c
    echo "0ed3ec533aef79b2f312155931cf7b1080009ac0c5b4c2bcfeb678ac948e0810  wine-mono-8.1.0-x86.msi" | sha256sum -c
    xvfb
    WINEDLLOVERRIDES="mscoree,mshtml=" wineboot -i
    wine msiexec /i "$WORK/dl"/wine-mono-8.1.0-x86.msi /qn
    mkdir -p "$B" && python3 -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" \
      "$WORK/dl"/BizHawk-1.11.6.zip "$B"
    ;;
  run)
    MOVIE=$2 FROM=$3 TO=$4 EVERY=$5 LEN=$6 OUTFILE=$7 T=${8:-7200}
    xvfb
    mkdir -p "$B/work/out"
    rm -f "$B/work/out/"*   # states live in work/, not out/
    cp "$HERE/dump116.lua" "$B/work/"
    cp "$ROOT/vanilla/gh-j.sfc" "$B/work/gh-j.sfc"
    cp "$MOVIE" "$B/work/movie.bk2"
    printf 'OUT = "C:\\\\bh116\\\\work\\\\out\\\\"\nFROM = %d\nTO = %d\nEVERY = %d\nLEN = %d\n' \
      "$FROM" "$TO" "$EVERY" "$LEN" >"$B/work/dump_params.lua"
    [ -n "${BH_SAVE:-}" ] && printf 'SAVE = "C:\\\\bh116\\\\work\\\\%s.State"\n' "$BH_SAVE" >>"$B/work/dump_params.lua"
    [ -n "${BH_LOAD:-}" ] && printf 'LOAD = "C:\\\\bh116\\\\work\\\\%s.State"\n' "$BH_LOAD" >>"$B/work/dump_params.lua"
    cat >"$B/config.ini" <<'EOF'
{"DispMethod": 1, "SoundEnabled": false, "SoundOutputMethod": 3,
 "RecentLua": {"recentlist": ["C:\\bh116\\work\\dump116.lua"], "MAX_RECENT_FILES": 8, "AutoLoad": true},
 "CommonToolSettings": {"BizHawk.Client.EmuHawk.LuaConsole": {"AutoLoad": true, "SaveWindowPosition": false,
                        "TopMost": false, "FloatingWindow": false}}}
EOF
    cd "$B"
    timeout "$T" wine EmuHawk.exe --movie='work\movie.bk2' 'work\gh-j.sfc' >"$B/work/out/emuhawk.log" 2>&1 || true
    cat "$B/work/out/dump.log"
    mkdir -p "$(dirname "$OUTFILE")"
    cp "$B/work/out/wram.bin" "$OUTFILE"
    ;;
  *) sed -n 2,6p "$0"; exit 2 ;;
esac
