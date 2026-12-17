"""Assemble a separate, one-core private build based on the exact R7 recipe."""
from hashlib import sha256
import io
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'build'))
from deploy_r7 import package, replace

RUNS = '/mnt/media_8tb_1/helworks-runs/ps3-harness'
TARGET = 'helena@192.168.15.12'


def assemble(parts):
    manifest = ''.join(sha256(raw).hexdigest()+'  '+name+'\n' for name, raw in parts.items()).encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as archive:
        for name, raw in (parts | {'recipe.sha256': manifest}).items():
            info = tarfile.TarInfo(name)
            info.mode = 0o600
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
    return sha256(manifest).hexdigest(), buffer.getvalue()


def build():
    pin, raw = package()
    if pin != '057b0e00b2c261b9200092d3ba9a35d3c37b510c13f84501b1c1a5df53924f27':
        raise ValueError('unexpected R7 recipe')
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        files = {f.name: archive.extractfile(f).read().decode() for f in archive if f.name != 'recipe.sha256'}
    script = replace(files['build.sh'], 'P='+RUNS+'/build-r7', 'P=$(pwd -P)')
    files['build.sh'] = replace(script, '--cpuset-cpus=6,7 --cpus=2', '--cpuset-cpus=7 --cpus=1')
    site = 'python3 -B /out/apply7.py "$E"'
    files['incremental.sh'] = replace(files['incremental.sh'], site, site+'\npython3 -B /out/apply_elapsed.py "$E"')
    files['prepare.py'] = replace(files['prepare.py'], '"emucap/vm_video.h",',
                                  '"emucap/vm_video.h","emucap/elapsed.h","emucap/elapsed.inc",')
    for name in ('prepare.py', 'verify.py'):
        files[name] = replace(files[name], 'b"vm_video",', 'b"vm_video",b"elapsed_checkpoint",')
    for name in ('apply_elapsed.py', 'elapsed.h', 'elapsed.inc'):
        files[name] = (HERE/name).read_text()
    return assemble({name: text.encode() for name, text in files.items()})


def send(pin, raw, kind, action):
    folder = f'{kind}-{pin[:16]}'
    command = f"""set -eu
umask 077
cd {RUNS}
test "$(pwd -P)" = {RUNS}
mkdir -m 700 {folder}
cd {folder}
test "$(pwd -P)" = {RUNS}/{folder}
test "$(stat -c %a:%u .)" = "700:$(id -u)"
tar --no-same-owner -xf -
echo "{pin}  recipe.sha256" | sha256sum --quiet -c -
sha256sum -c --quiet recipe.sha256
exec taskset -c 7 {action}
"""
    print(folder, pin, flush=True)
    subprocess.run(['ssh', '-o', 'BatchMode=yes', TARGET, command], input=raw, check=True)


if __name__ == '__main__':
    pin, raw = build()
    send(pin, raw, 'build-elapsed', 'nice -n 19 ionice -c3 bash build.sh '+pin)
