cd "$(dirname "$0")/../.." || exit 1
SNESRECOMP_IBRWATCH=C1A3FE-C1A3FE GH_STOP_FRAME=${2:-21000} web/build-${1:-x}-jp/gh-verify vanilla/gh-j.sfc sess/tas-orig 2>&1 >/dev/null \
 | grep '\[ibr\] call' | grep 'aot_ret=1073741823' | awk '{print $4, $6}' | sort | uniq -c | sort -rn | head -20
