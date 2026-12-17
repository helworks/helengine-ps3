#!/usr/bin/env bash
set -euo pipefail
umask 077
cd /tmp
test -f /.dockerenv
test "$(ls /sys/class/net)" = lo
test ! -e /dev/snd
test ! -e /dev/dri
cp /private.tar /tmp/verified.tar
printf '%s  %s\n' "$ARCHIVE" /tmp/verified.tar "$MARKERS" /markers.tar | sha256sum --quiet -c -
tar xf /tmp/verified.tar
tar xf /markers.tar
export HOME=/tmp TZ=UTC LIBGL_ALWAYS_SOFTWARE=1
export EMUCAP_REPO_ROOT=/tmp/emucap
export EMUCAP_RPCS3_BIN=$EMUCAP_REPO_ROOT/adapters/rpcs3/work/build/emucap-rpcs3-host
export EMUCAP_RPCS3_EXE=/tmp/cache/bin/rpcs3
export EMUCAP_RPCS3_FIRMWARE=/tmp/firmware/ps3/installed
export EMUCAP_RPCS3_CACHE=/tmp/llvm
if test -d /dev-llvm; then
    export EMUCAP_RPCS3_CACHE=/dev-llvm
else
    mkdir -m 700 "$EMUCAP_RPCS3_CACHE"
fi
export EMUCAP_RPCS3_PPU_DECODER='Recompiler (LLVM)' EMUCAP_RPCS3_DETERMINISTIC=1
if [[ $1 == interpreter ]]; then
    export EMUCAP_RPCS3_PPU_DECODER='Interpreter (static)'
fi
export EMUCAP_NATIVE_RUNTIME_DIR=/tmp/runtime EMUCAP_EMU_HOME=/tmp/machine TMPDIR=/tmp/qt-tmp
server=/tmp/build/candidates/emucap-mcp-d1d301c/emucap-mcp
mkdir -m 700 "$EMUCAP_NATIVE_RUNTIME_DIR" "$EMUCAP_EMU_HOME" "$TMPDIR"
test -d "$EMUCAP_RPCS3_FIRMWARE/dev_flash/sys"
test -x "$EMUCAP_RPCS3_BIN"
test -x "$EMUCAP_RPCS3_EXE"
test -x "$server"
sha256sum --quiet -c - <<'PINS'
438c8819ca7be58fc97ff65d4398631cd399599963cc66730d262cb5cda08cd2  cache/bin/rpcs3
71a52083f6186a5a9d7d8b3c48563105e4ddd104e35c6066058762ce30f162ac  build/candidates/emucap-mcp-d1d301c/emucap-mcp
a250b3c2ad421676500a398d7e2bc7053ac84d4812e7b87f8784057ccf571888  emucap/adapters/rpcs3/work/build/emucap-rpcs3-host
PINS
/lib64/ld-linux-x86-64.so.2 --list "$EMUCAP_RPCS3_EXE" >/dev/null
command -v Xvfb >/dev/null
if [[ $1 == session || $1 == interpreter ]]; then
    Xvfb -displayfd 5 -screen 0 1280x720x24 -nolisten tcp 5>/tmp/display >/tmp/xvfb.log 2>&1 &
    pid=$!
    until test -s /tmp/display; do kill -0 "$pid"; sleep 0.1; done
    export DISPLAY=":$(cat /tmp/display)"
fi
export EMUCAP_PORT=47800
exec "$server"
