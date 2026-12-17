#!/usr/bin/env bash
# Only the emulator and Xvfb inside this container have access to the private display.
set -euo pipefail
umask 077
profile=$1
name=$2
pin=$3
receipt=$4
binary=$5
[[ $# = 5 && $profile =~ ^[a-z0-9-]+$ && $name =~ ^[a-z0-9-]{1,50}$ ]]
for sha in "$pin" "$receipt" "$binary"; do [[ $sha =~ ^[a-f0-9]{64}$ ]]; done
runs=/mnt/media_8tb_1/helworks-runs/ps3-harness
base=$HOME/dev/helworks/builds/demodisc/ps3/pause-recover-20261215-r4
root=$HOME/dev/helworks-emu
game=$root/games/ps3/menu
host=$root/emucap/adapters/rpcs3/work/rpcs3/build-emucap/bin/rpcs3
mcp=$root/build/candidates/emucap-mcp-d1d301c/emucap-mcp
image=sha256:43031fd895a2fbd55371dcf9153e888607d00feb66db6a40e74a045b7090e480
tools=$runs/tools-r5d
suite=$(cd "$(dirname "$0")" && pwd -P)
build=$runs/tuning-build
out=$runs/tuning/$name
[[ "$(realpath "$runs")" = "$runs" && "$suite" = "$runs"/tuning/scripts-* && ! -e "$out" ]]
verify() (
    cd "$suite"
    echo "$receipt  files.sha256" | sha256sum -c --quiet
    sha256sum -c --quiet files.sha256
    python3 -B verify.py "$build" "$pin"
    cd "$tools"
    echo "21cba7e37204572d40ac15a30a21dcbf18735efc1b1617ba85c733a63f3dacf5  files.sha256" | sha256sum -c --quiet
    sha256sum -c --quiet files.sha256
    test -z "$(find . -type l -print -quit)"
    test "$(find . -type f | wc -l)" -eq "$((1+$(wc -l < files.sha256)))"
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
exec 9<"$root/build/.emucap-linux-slots/6.lock"
flock -n 9 || exit 75
for id in $(docker ps -q); do
    cpus=$(docker inspect --format '{{.HostConfig.CpusetCpus}}' "$id")
    [[ ! "$cpus" =~ (^|,)(6|7)(,|$) && ! "$cpus" =~ [0-6]-[67] ]] || exit 75
done
test "$(df --output=avail -B1 "$runs" | tail -1)" -gt 53687091200
mkdir -m 700 "$out"
trap verify EXIT
printf '%s\n' "$receipt" > "$out/tools.sha256"
docker run --rm --init --pull=never --name ps3-harness-$$ --network none --read-only \
  --cap-drop=ALL --security-opt=no-new-privileges --user "$(id -u):$(id -g)" \
  --cpuset-cpus=6,7 --cpus=2 --memory=12g --memory-swap=12g --pids-limit=512 --shm-size=2g \
  --tmpfs /tmp:rw,exec,size=1g,mode=1777 -e HOME=/tmp -e TZ=UTC -e LIBGL_ALWAYS_SOFTWARE=1 \
  -e PS3_PROBE_SHA256="$binary" -e PS3_TUNING="$profile" -e SDL_AUDIODRIVER=dummy -e ALSA_CONFIG_PATH=/dev/null \
  --mount "type=bind,src=$suite,dst=/tune,readonly" \
  --mount "type=bind,src=$root/emucap,dst=$root/emucap,readonly" \
  --mount "type=bind,src=$root/firmware/ps3/installed,dst=$root/firmware/ps3/installed,readonly" \
  --mount "type=bind,src=$game,dst=$game,readonly" \
  --mount "type=bind,src=$mcp,dst=$mcp,readonly" \
  --mount "type=bind,src=$build/rpcs3,dst=$host,readonly" \
  --mount "type=bind,src=$build/build.json,dst=/build.json,readonly" \
  --mount "type=bind,src=$base/pilot,dst=/pilot,readonly" \
  --mount "type=bind,src=$base/cube,dst=/cube,readonly" \
  --mount "type=bind,src=$base/free,dst=/free,readonly" \
  --mount "type=bind,src=$tools/runtime,dst=/runtime,readonly" \
  --mount "type=bind,src=$tools/collect,dst=/collect,readonly" \
  --mount "type=bind,src=$tools/memory,dst=/memory,readonly" \
  --mount "type=bind,src=$tools/capture,dst=/capture,readonly" \
  --mount "type=bind,src=$out,dst=/result" \
  --tmpfs "/private:rw,nosuid,nodev,size=3g,mode=0700,uid=$(id -u),gid=$(id -g)" \
  -w /tmp "$image" nice -n 19 ionice -c3 timeout -k 10 1200 bash -ec '
    umask 077
    persist() {
      for file in process.log xvfb.log route.jsonl rsx.log clock.log trace.json summary.json; do
        if [[ -f /private/$file && ! -L /private/$file ]]; then
          cp --no-clobber "/private/$file" /result/
        fi
      done
    }
    trap persist EXIT
    Xvfb -displayfd 5 -screen 0 1280x720x24 -nolisten tcp 5>/tmp/display >/private/xvfb.log 2>&1 &
    export HELWORKS_PS3_XVFB_PID=$!
    until test -s /tmp/display; do kill -0 "$HELWORKS_PS3_XVFB_PID"; sleep 0.1; done
    export DISPLAY=":$(cat /tmp/display)"
    python3 -B -u /tune/trial.py >/private/process.log 2>&1' > "$out/docker.log" 2>&1 || {
        rc=$?
        tail -c 500 "$out/docker.log" >&2
        if test -f "$out/process.log"; then tail -c 1300 "$out/process.log" >&2; fi
        exit "$rc"
    }
test -s "$out/summary.json"
echo "sealed $name"
