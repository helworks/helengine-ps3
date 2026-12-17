"""Build a separate R7 recipe in memory from the verified R6 inputs."""
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import tarfile

import deploy_r6

HERE = Path(__file__).resolve().parent
OUT = "/mnt/media_8tb_1/helworks-runs/ps3-harness/build-r7"
RECIPE = "c3985b0eb4bb2cea1ed4f57583b60951f058dfe76334e9788c7e3e194570a7a4"
SOURCE = "14853762399364095518cd41b242b402eed87bcc47aa267d11d5beb92b942b11"


def replace(text,anchor,value):
    """Refuse stale recipes or ambiguous insertion sites."""
    if text.count(anchor)!=1:
        raise ValueError(anchor)
    return text.replace(anchor,value)


def derive():
    """Retain the R6 checkout, slot, cache and ELF checks, adding a private LV2 copy."""
    pin,raw = deploy_r6.package()
    if pin!=RECIPE:
        raise ValueError("changed R6 recipe")
    with tarfile.open(fileobj=io.BytesIO(raw)) as source:
        files = {entry.name:source.extractfile(entry).read().decode()
                 for entry in source if entry.name!="recipe.sha256"}
    for name in ("build.sh","incremental.sh","prepare.py","verify.py"):
        files[name] = files[name].replace("r6.patch","r7.patch").replace("R6","R7")
    build = replace(files["build.sh"],"ps3-harness/build-r6","ps3-harness/build-r7")
    anchor = ' --mount "type=bind,src=$R,dst=/r4,readonly"'
    mounts = (' --mount "type=bind,src=$E/Cell/lv2,dst=/lv2-source,readonly" \\\n'
              ' --tmpfs "$E/Cell/lv2:rw,size=32m,mode=1777" \\\n')
    files["build.sh"] = replace(build,anchor,mounts+anchor)
    incremental = files["incremental.sh"]
    anchor = 'python3 -B /out/apply6.py "$E"'
    tasks = f"""
test ! -w /lv2-source/sys_rsx.cpp
cp -a --no-preserve=ownership /lv2-source/* "$E/Cell/lv2/"
echo '{SOURCE}  /lv2-source/sys_rsx.cpp' | sha256sum -c --quiet
cmp /lv2-source/sys_rsx.cpp "$E/Cell/lv2/sys_rsx.cpp"
chmod u+w "$E/Cell/lv2/sys_rsx.cpp"
python3 -B /out/apply7.py "$E"
"""
    incremental = replace(incremental,anchor,anchor+tasks)
    start = incremental.index("obj=rpcs3/Emu/")
    end = incremental.index('python3 -B /out/prepare.py "$E" --publish',start)
    files["incremental.sh"] = incremental[:start]+"python3 -B /out/ninja_r7.py\n"+incremental[end:]
    prepare = replace(files["prepare.py"],'"emucap/vm_video.h")',
                      '"emucap/vm_video.h","Cell/lv2/sys_rsx.cpp")')
    prepare = replace(prepare,'original = Path("/r4")/name',
                      'original = Path("/lv2-source/sys_rsx.cpp") if name=="Cell/lv2/sys_rsx.cpp" else Path("/r4")/name')
    files["prepare.py"] = replace(prepare,'.open("xb") as file:\n            file.write(raw)',
                                  '.open("wb") as file:\n            file.write(raw)')
    files["verify.py"] = replace(files["verify.py"],'    elf = ',
        '    if b"+++ b/Cell/lv2/sys_rsx.cpp\\n" not in (root/"r7.patch").read_bytes():\n'
        '        raise ValueError("missing RSX diff")\n    elf = ')
    files["ninja_r7.py"] = (HERE/"ninja_r7.py").read_text()
    return {name:text.encode() for name,text in files.items()}


def package():
    """Bind the exact RSX patch script and the two-object plan to the recipe manifest."""
    parts = derive()
    parts["apply7.py"] = (HERE.parent/"memory/apply7.py").read_bytes()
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
{"true" if retry else "mkdir -m 700 build-r7"}
cd build-r7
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
