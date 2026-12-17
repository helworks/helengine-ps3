"""Send only the reviewed recipe and VM inputs to a fresh private build destination."""
import hashlib
import io
import os
import re
from pathlib import Path
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
OUT = "/mnt/media_8tb_1/helworks-runs/ps3-harness/build-r6"


def package():
    """Assemble a manifest and a tar stream entirely in memory."""
    import deploy
    if deploy.package()[0]!="530f20fc24f4d661c2def59a18d99c0ee5c03bcbe247249b70f6e2a1e0c2a77b":
        raise ValueError("changed R5 inputs")
    parts = {p.name:p.read_bytes() for p in
             [HERE.parent/"memory"/name for name in ("apply.py","vm_census.h","apply6.py","vm_video.h")]}
    for name in ("build.sh","incremental.sh","prepare.py","verify.py"):
        script = (HERE/name).read_text()
        script = script.replace("r5.patch","r6.patch").replace("R5","R6")
        script = script.replace("ps3-harness/build","ps3-harness/build-r6").replace("slots/7.lock","slots/6.lock")
        script = script.replace("cpuset-cpus=0,1","cpuset-cpus=6,7")
        script = script.replace("awk '$1>=7{exit 75}' /proc/loadavg", """awk '/^cpu[67] /{ t[$1]=$2+$3+$4+$5+$6+$7+$8+$9; i[$1]=$5 } END {for(c in i) print c,t[c],i[c]}' /proc/stat | (
            read -r cpu1 total1 idle1
            read -r cpu2 total2 idle2
            sleep 2
            awk -v a="$cpu1" -v b="$cpu2" -v ta="$total1" -v tb="$total2" -v ia="$idle1" -v ib="$idle2" '
                $1==a || $1==b {t=$2+$3+$4+$5+$6+$7+$8+$9; if ($5-($1==a?ia:ib)<0.7*(t-($1==a?ta:tb))) exit 75}' /proc/stat
        )""")
        script = script.replace('python3 -B /out/apply.py "$E"', 'python3 -B /out/apply.py "$E"\npython3 -B /out/apply6.py "$E"')
        script = script.replace('"emucap/vm_census.h")','"emucap/vm_census.h","emucap/vm_video.h")')
        script = script.replace('b"vm_backing4k"', 'b"vm_backing4k",b"vm_video",b"HELWORKS_PS3_VM_DIR"')
        parts[name] = script.encode()
    manifest = "".join(hashlib.sha256(raw).hexdigest()+"  "+name+"\n" for name,raw in parts.items()).encode()
    parts["recipe.sha256"] = manifest
    buffer = io.BytesIO()
    with tarfile.open(mode="w",fileobj=buffer) as stream:
        for name,raw in parts.items():
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            info.mode = 0o600
            stream.addfile(info,io.BytesIO(raw))
    return hashlib.sha256(manifest).hexdigest(),buffer.getvalue()


def main():
    """Refuse an existing build directory and verify private modes before uploading."""
    target = os.environ["HELWORKS_SSH_TARGET"]
    if not target or target.startswith("-") or any(c.isspace() for c in target):
        raise ValueError("invalid SSH target")
    pin,raw = package()
    retry = os.getenv("HELWORKS_RETRY_RECIPE","")
    if retry and not re.fullmatch("[a-f0-9]{64}",retry):
        raise ValueError("bad retry hash")
    print(pin,flush=True)
    command = f"""set -eu
umask 077
cd /mnt/media_8tb_1/helworks-runs
test "$(pwd -P)" = /mnt/media_8tb_1/helworks-runs
test "$(findmnt -n -o FSTYPE -T .)" = ntfs3
mkdir -p -m 700 ps3-harness
cd ps3-harness
test "$(pwd -P)" = {OUT.rsplit("/",1)[0]}
{"true" if retry else "mkdir -m 700 build-r6"}
cd build-r6
test "$(pwd -P)" = {OUT}
test "$(stat -c %a:%u .)" = "700:$(id -u)"
test ! -e build.json && test ! -e rpcs3 || exit 1
if [ -n "{retry}" ]; then
  echo "{retry}  recipe.sha256" | sha256sum --quiet -c -
  sha256sum -c --quiet recipe.sha256
  test -z "$(find . -type l -print -quit)"
fi
tar --no-same-owner -xf -
exec taskset -c 6,7 nice -n 19 ionice -c3 bash build.sh {pin}
"""
    subprocess.run(["ssh","-o","BatchMode=yes",target,command],input=raw,check=True)


if __name__=="__main__":
    main()
