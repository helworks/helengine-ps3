"""Send only the reviewed recipe and VM inputs to a fresh private build destination."""
import hashlib
import io
import os
import re
from pathlib import Path
import subprocess
import tarfile

HERE = Path(__file__).resolve().parent
OUT = "/mnt/media_8tb_1/helworks-runs/ps3-harness/tuning-build"


def package():
    """Assemble a manifest and a tar stream entirely in memory."""
    parts = {p.name:p.read_bytes() for p in
             [HERE/"build.sh",HERE/"incremental.sh",HERE/"prepare.py",HERE/"verify.py",
              HERE/"ninja.py",HERE.parent/"apply.py",HERE.parent/"helworks_tuning.inc",
              HERE.parents[1]/"memory/vm_census.h",HERE.parents[1]/"helworks_io.h",
              HERE.parents[1]/"rpcs3-io.patch"]}
    parts["memory.py"] = (HERE.parents[1]/"memory/apply.py").read_bytes()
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
{"true" if retry else "mkdir -m 700 tuning-build"}
cd tuning-build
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
