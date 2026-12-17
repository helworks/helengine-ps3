#!/usr/bin/env bash
# Only the emulator and Xvfb inside this container have access to the private display.
set -euo pipefail
umask 077
mode=$1
name=$2
receipt=$3
[[ $# = 3 && $mode =~ ^(census|surface|pause|frames|suite)$ && $name =~ ^ps3-[a-z0-9-]{1,56}$ && $receipt =~ ^[0-9a-f]{64}$ ]]
tools=$(cd "$(dirname "$0")/.." && pwd -P)
runs=/mnt/media_8tb_1/helworks-runs/ps3-harness
base=$HOME/dev/helworks/builds/demodisc/ps3/pause-recover-20261215-r4
root=$HOME/dev/helworks-emu
game=$root/games/ps3/menu
host=$root/emucap/adapters/rpcs3/work/rpcs3/build-emucap/bin/rpcs3
mcp=$root/build/candidates/emucap-mcp-d1d301c/emucap-mcp
image=sha256:43031fd895a2fbd55371dcf9153e888607d00feb66db6a40e74a045b7090e480
pin=160177ad21d55a4d53373437e1af4a0a27f31eb4411b2c185c4833deaa49cf44
binary=ffb058f6c5f725f0b7e9a3373904141b64dbdefafe89ab18a4198d3c95ada9b5
out=$runs/$name
[[ "$(realpath "$runs")" = "$runs" && "$tools" = "$runs"/tools-* && ! -e "$out" ]]
verify() (
    cd "$tools"
    echo "$receipt  files.sha256" | sha256sum -c --quiet
    sha256sum -c --quiet files.sha256
    test -z "$(find . -type l -print -quit)"
    test "$(find . -type f | wc -l)" -eq "$((1+$(wc -l < files.sha256)))"
    python3 -B runtime/verify_build.py "$runs/build-r7" "$pin"
    cd "$base"
    sha256sum -c --quiet <<'PINS'
020f4baaa6cd0865b8b84721ed0535a52209aad9eceaf9084927f95f63936c63  pilot/files.sha256
d781bb08208869803d1e9b98faf6f8919df183f47f8f4292aa03982412cc47e5  cube/files.sha256
2950655e22c968f1f87e13d1193e39614d2f92ac340411e07434a0e22a367589  free/files.sha256
PINS
    for d in pilot cube free; do
        (cd "$d" && sha256sum -c --quiet files.sha256 && test -z "$(find . -type l -print -quit)")
    done
)
verify
media=()
if [[ $mode != census ]]; then
    sha256sum -c --quiet "$tools/runtime/media.sha256"
    while read -r sha file; do
        [[ $file =~ ^/usr/(bin/ff(mpeg|probe)|lib/x86_64-linux-gnu/lib[A-Za-z0-9._+-]+)$ ]]
        media+=(--mount "type=bind,src=$(realpath "$file"),dst=$file,readonly")
    done < "$tools/runtime/media.sha256"
    test "${#media[@]}" = 60
fi
exec 9<"$root/build/.emucap-linux-slots/7.lock"
flock -n 9 || exit 75
if [[ $mode != census ]]; then
    exec 8<"$root/build/.emucap-linux-slots/rec-0.lock"
    flock -n 8 || exit 75
fi
test "$(df --output=avail -B1 "$runs" | tail -1)" -gt 53687091200
ram=16
data=11
if [[ $mode = frames ]]; then ram=24; data=18; fi
if [[ $mode = suite ]]; then ram=31; data=25; fi
awk -v ram="$ram" '/^MemAvailable:/ { exit ($2 < (ram+4)*1024*1024) }' /proc/meminfo
mkdir -m 700 "$out"
trap verify EXIT
printf '%s\n' "$receipt" > "$out/tools.sha256"
docker run --rm --init --pull=never --name ps3-harness-$$ --network none --read-only \
  --cap-drop=ALL --security-opt=no-new-privileges --user "$(id -u):$(id -g)" \
  --cpuset-cpus=0,1,4,5 --cpus=4 --memory="${ram}g" --memory-swap="${ram}g" --pids-limit=512 --shm-size=2g \
  --tmpfs /tmp:rw,exec,size=1g,mode=1777 -e HOME=/tmp -e TZ=UTC -e LIBGL_ALWAYS_SOFTWARE=1 \
  --tmpfs /private:rw,noexec,size="${data}g",mode=0700,uid=1000,gid=1000 \
  -e PS3_PROBE_SHA256="$binary" -e PS3_HARNESS_MODE="$mode" \
  "${media[@]}" \
  --mount "type=bind,src=$root/emucap,dst=$root/emucap,readonly" \
  --mount "type=bind,src=$root/firmware/ps3/installed,dst=$root/firmware/ps3/installed,readonly" \
  --mount "type=bind,src=$game,dst=$game,readonly" \
  --mount "type=bind,src=$mcp,dst=$mcp,readonly" \
  --mount "type=bind,src=$runs/build-r7/rpcs3,dst=$host,readonly" \
  --mount "type=bind,src=$runs/build-r7/build.json,dst=/build.json,readonly" \
  --mount "type=bind,src=$base/pilot,dst=/pilot,readonly" \
  --mount "type=bind,src=$base/cube,dst=/cube,readonly" \
  --mount "type=bind,src=$base/free,dst=/free,readonly" \
  --mount "type=bind,src=$tools/runtime,dst=/runtime,readonly" \
  --mount "type=bind,src=$tools/history,dst=/history,readonly" \
  --mount "type=bind,src=$tools,dst=/review/helengine-ps3/tools/harness,readonly" \
  --mount "type=bind,src=$tools/collect,dst=/collect,readonly" \
  --mount "type=bind,src=$tools/frames,dst=/frames,readonly" \
  --mount "type=bind,src=$tools/memory,dst=/memory,readonly" \
  --mount "type=bind,src=$tools/capture,dst=/capture,readonly" \
  --mount "type=bind,src=$tools/sampling,dst=/sampling,readonly" \
  --mount "type=bind,src=$out,dst=/result" \
  -w /tmp "$image" bash -ec '
    umask 077
    test "$(id -u)" = 1000
    if test "$PS3_HARNESS_MODE" != census; then bash /sampling/build.sh /tmp/ps3-sample; fi
    taskset -c 4 Xvfb -displayfd 5 -screen 0 1280x720x24 -nolisten tcp 5>/tmp/display >/private/xvfb.log 2>&1 &
    export HELWORKS_PS3_XVFB_PID=$!
    until test -s /tmp/display; do kill -0 "$HELWORKS_PS3_XVFB_PID"; sleep 0.1; done
    export DISPLAY=":$(cat /tmp/display)"
    rc=0
    modes=("$PS3_HARNESS_MODE")
    if test "$PS3_HARNESS_MODE" = suite; then modes=(pause frames); fi
    for phase in "${modes[@]}"; do
        if [[ $phase = pause || $phase = frames ]]; then
            python3 -B /runtime/diagnose.py "$phase" import
        fi
    done
    for phase in "${modes[@]}"; do
        directory=/private
        if [[ $phase = pause || $phase = frames ]]; then
            directory=/private/$phase
            mkdir -m 700 "$directory"
        fi
        PS3_HARNESS_MODE=$phase timeout -k 10 1200 python3 -B -u /runtime/session.py >"$directory/process.log" 2>&1 || rc=$?
        tail -c 1400 "$directory/process.log"
        if test "$rc" != 0; then break; fi
    done
    for phase in "${modes[@]}"; do
        if [[ $phase = pause || $phase = frames ]]; then
            test -d "/private/$phase" || continue
        fi
        python3 -B /runtime/export.py "$rc" "$phase"
    done
    if test "$rc" = 0; then
        for phase in "${modes[@]}"; do
            if [[ $phase = pause || $phase = frames ]]; then
                timeout -k 10 600 python3 -B -u /runtime/diagnose.py "$phase" review >"/result/$phase-review.log" 2>&1 || rc=$?
                tail -c 700 "/result/$phase-review.log"
            fi
        done
    fi
    exit "$rc"' > "$out/process.log" 2>&1 || {
        rc=$?
        tail -c 1800 "$out/process.log" >&2
        exit "$rc"
    }
(cd "$out" && sha256sum -c -- *.tar.sha256)
echo "sealed $name"
