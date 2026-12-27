#!/usr/bin/env bash
# Cross-compile the desktop build for Windows and check it against the Linux one.
#
#   tools/build-windows.sh        from the repo root (Ubuntu 24.04; WSL works)
#
# Needs: apt mingw-w64 libz-mingw-w64-dev; port/src/gen (port/tools/regen.sh);
# port/build (the Linux desktop build) and vanilla/gh-agtp.sfc for the gate.
# Output: port/build-win/FrontMissionGunHazardSNESRecomp.exe, statically linked
# (system DLLs only), GUI subsystem (no console window). The player supplies the ROM: put gh-agtp.sfc beside it.
#
# Gate (WSL only, where Windows executables run from Linux): both builds run
# INPUT_SCRIPT (default: none, so the attract demo) headless for FRAMES frames
# with --framedump; every frame's WRAM must be identical. Prints "windows
# parity OK (N frames)". The run happens in a Windows temp directory because
# the exe anchors its config and saves beside itself.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
ROM="${ROM:-vanilla/gh-agtp.sfc}"
FRAMES="${FRAMES:-3000}"
EXE=port/build-win/FrontMissionGunHazardSNESRecomp.exe

cmake -S port -B port/build-win -DCMAKE_TOOLCHAIN_FILE="$ROOT/tools/cmake/mingw-w64-x86_64.cmake" \
  -DCMAKE_BUILD_TYPE=Release >/dev/null
cmake --build port/build-win -j"$(nproc)" >/dev/null
if x86_64-w64-mingw32-objdump -p "$EXE" | grep -i "DLL Name" | grep -viE \
  "(advapi32|comdlg32|dbghelp|gdi32|imm32|kernel32|msvcrt|ole32|oleaut32|setupapi|shell32|user32|version|winmm)\.dll"; then
  echo "windows build imports a non-system DLL (above)"; exit 2
fi
ls -la "$EXE"

if [ ! -e /proc/sys/fs/binfmt_misc/WSLInterop ]; then
  echo "not WSL: built, parity gate skipped"; exit 0
fi
TMPW="$(wslpath "$(cmd.exe /c 'echo %TEMP%' 2>/dev/null | tr -d '\r')")/gh-wingate"
TMPL="$(mktemp -d)"
rm -rf "$TMPW"; mkdir -p "$TMPW"
cp "$EXE" "$ROM" "$TMPW/"
# The same config.ini on both sides (the Linux build's).
cp port/build/config.ini port/build/keybinds.ini "$TMPW/"
cp port/build/config.ini port/build/keybinds.ini "$TMPL/"
script_args=() ; wscript_args=()
if [ -n "${INPUT_SCRIPT:-}" ]; then
  cp "$INPUT_SCRIPT" "$TMPW/in.script"
  script_args=(--input-script "$INPUT_SCRIPT")
  wscript_args=(--input-script "$(wslpath -w "$TMPW/in.script")")
fi
export SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy WSLENV=SDL_VIDEODRIVER:SDL_AUDIODRIVER
(cd "$TMPW" && ./FrontMissionGunHazardSNESRecomp.exe --no-launcher \
  --rom "$(wslpath -w "$TMPW/$(basename "$ROM")")" "${wscript_args[@]}" \
  --exit-at-frame "$FRAMES" --framedump "$(wslpath -w "$TMPW/fd")" >"$TMPW/out.log" 2>&1 </dev/null)
(cd "$TMPL" && port_exe="$ROOT/port/build/FrontMissionGunHazardSNESRecomp" && \
  "$port_exe" --no-launcher --config "$TMPL/config.ini" --rom "$ROOT/$ROM" "${script_args[@]}" \
  --exit-at-frame "$FRAMES" --framedump "$TMPL/fd" >"$TMPL/out.log" 2>&1)
n=0 bad=0
for f in "$TMPL"/fd/*_wram.bin; do
  n=$((n + 1))
  cmp -s "$f" "$TMPW/fd/$(basename "$f")" || bad=$((bad + 1))
done
if [ "$n" -eq "$FRAMES" ] && [ "$bad" -eq 0 ]; then
  echo "windows parity OK ($n frames)"
  rm -rf "$TMPW" "$TMPL"
else
  echo "windows parity FAILED: $bad of $n frames differ (expected $FRAMES); kept $TMPW $TMPL"; exit 2
fi
