#!/usr/bin/env bash
set -euo pipefail
umask 077
P=/mnt/media_8tb_1/helworks-runs/ps3-harness/tuning-build
R=/home/helena/dev/helworks/builds/demodisc/ps3/pause-recover-20261215-r4/incremental
ROOT=/home/helena/dev/helworks-emu
S=$ROOT/emucap/adapters/rpcs3/work/rpcs3
E=$S/rpcs3/Emu
B=$S/build-emucap
I=sha256:43031fd895a2fbd55371dcf9153e888607d00feb66db6a40e74a045b7090e480
cd "$P"
test "$(pwd -P)" = "$P"
test "$(stat -c %a:%u .)" = "700:$(id -u)"
test "$(findmnt -n -o FSTYPE -T .)" = ntfs3
test "$(df --output=avail -B1 . | tail -1)" -gt 1073741824
test ! -e build.json && test ! -e rpcs3 || exit 1
echo "$1  recipe.sha256" | sha256sum --strict --quiet -c
sha256sum --strict --quiet -c recipe.sha256
exec 9<"$ROOT/build/.emucap-linux-slots/6.lock"
flock -n 9 || exit 75
python3 -B - <<'PY'
from pathlib import Path
import time

def usage():
    """Sample only the CPUs reserved for this compiler."""
    lines = Path("/proc/stat").read_text().splitlines()
    return {line.split()[0]:list(map(int,line.split()[1:9])) for line in lines
            if line.startswith(("cpu6 ","cpu7 "))}

start = usage()
time.sleep(2)
for cpu,after in usage().items():
    delta = [a-b for a,b in zip(after,start[cpu])]
    if delta[3]<0.7*sum(delta):
        raise SystemExit(75)
PY
awk '/MemAvailable:/{if ($2<10485760) exit 75}' /proc/meminfo
test "$(stat -c %u "$R")" = "$(id -u)"
docker run --rm --pull never --network none --read-only --log-driver=none \
 --cap-drop ALL --security-opt=no-new-privileges --user "$(id -u):$(id -g)" \
 --cpuset-cpus=6,7 --cpus=2 --memory=8g --memory-swap=8g --pids-limit=256 \
 --tmpfs /tmp:rw,exec,size=1g,mode=1777 -e HOME=/tmp -e E="$E" -e B="$B" \
 --mount "type=bind,src=$S,dst=$S,readonly" \
 --mount "type=bind,src=$R,dst=/r4,readonly" \
 --mount "type=bind,src=$S/rpcs3,dst=/base,readonly" \
 --tmpfs "$B:rw,exec,size=2g,mode=1777" --tmpfs "$S/rpcs3:rw,size=128m,mode=1777" \
 --mount "type=bind,src=$P,dst=/out" -w /tmp "$I" \
 nice -n 19 ionice -c3 timeout -k 10 1200 bash /out/incremental.sh > build.log 2>&1 || {
    tail -c 2300 build.log
    exit 1
}
sha256sum -c --quiet recipe.sha256
sha256sum build.log recipe.sha256 tuning.patch build.json rpcs3 > products.sha256
python3 -B verify.py . "$(sha256sum build.json | cut -c1-64)"
cat products.sha256
tail -c 700 build.log
