"""Transfer pinned offline PS3 execution inputs to the local development PC."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tarfile
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3] / 'builds/helengine-ps3/ps3/harness/runtime'
IMAGE = 'sha256:43031fd895a2fbd55371dcf9153e888607d00feb66db6a40e74a045b7090e480'
SSH = ['ssh', '-T', '-o', 'BatchMode=yes', 'helena@192.168.15.12']
CONFIG = 'dea62b7420899e0ca8179c0c1ce7b92b08937cecfb5716567a25fbf60b3c7f7f'
ARCHIVE = 'b45c1bc06d411cc3fcfc73edf8a526e3360a87f74826d210c5dd573a3f432d67'
MARKERS = 'b1f10d988183b1ec12e22b6fae06f0ab627e44aa0293aea8499ea529b15d8ec2'
MARKER_EXPORT = ('cd /home/helena/dev/helworks-emu && '
                 'tar --sort=name --owner=0 --group=0 --mtime=@0 --format=gnu -cf - '
                 'emucap/adapters/mesen2/launch.sh emucap/adapters/mednafen/launch.sh '
                 'emucap/adapters/mame-pc98/launch.sh')
EXPORT = ('cd /home/helena/dev/helworks-emu && '
          'tar --sort=name --owner=0 --group=0 --mtime=@0 --format=gnu -cf - '
          'emucap/adapters/rpcs3/work/build/emucap-rpcs3-host '
          'emucap/adapters/rpcs3/work/build/emucap-rpcs3-host.build-id '
          'emucap/contracts emucap/Cargo.toml build/candidates/emucap-mcp-d1d301c/emucap-mcp '
          'firmware/ps3/installed/dev_flash '
          '-C /home/helena/dev/helworks/builds/demodisc/ps3/pause-recover-20261215-r4/incremental '
          'cache/bin/rpcs3 build.json')


def check(ok, reason):
    """<summary>Reject unverified inputs before importing or launching anything.</summary>"""
    if not ok:
        raise ValueError(reason)


def sha(path):
    """<summary>Read the full private artifact without buffering it in RAM.</summary>"""
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def image():
    """<summary>Inspect the exact local image without resolving registry tags.</summary>"""
    found = subprocess.check_output(['docker', 'image', 'ls', '-a', '--no-trunc', '-q'], text=True)
    return IMAGE in found.splitlines()


def stage_image():
    """<summary>Import a digest-only export with no repository tags or registry access.</summary>"""
    if image():
        return
    lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
    check(lease.parent == Path('C:/sweet-temp') and lease.resolve(strict=True) == lease, 'private Sweet Storage required')
    archive = lease / 'linux.tar'
    if not archive.exists():
        with archive.open('xb') as output:
            subprocess.run([*SSH, 'docker image save ' + IMAGE], stdout=output, check=True)
    with tarfile.open(archive, 'r:') as source:
        item, = json.load(source.extractfile('manifest.json'))
        check(not item['RepoTags'], 'refusing tagged export')
        config = source.extractfile(item['Config']).read()
        check(hashlib.sha256(config).hexdigest() == CONFIG, 'unexpected config')
        index_blob = source.extractfile('blobs/sha256/' + IMAGE.split(':')[1]).read()
        check('sha256:' + hashlib.sha256(index_blob).hexdigest() == IMAGE, 'wrong OCI index')
        if 'index.json' in source.getnames():
            index = json.load(source.extractfile('index.json'))
            check([entry['digest'] for entry in index['manifests']] == [IMAGE], 'unexpected images')
            for entry in index['manifests']:
                check(not any(key in entry.get('annotations', {}) for key in (
                    'io.containerd.image.name', 'org.opencontainers.image.ref.name')), 'refusing named OCI manifest')
    subprocess.run(['docker', 'image', 'load', '--input', str(archive)], check=True)
    check(image(), 'private runtime image absent after import')


def stage_private(name, command, pin):
    """<summary>Retain only the reviewed firmware tree, Linux binaries and adapter metadata.</summary>"""
    target = ROOT / name
    if not target.exists():
        lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
        check(lease.parent == Path('C:/sweet-temp') and lease.resolve(strict=True) == lease, 'private Sweet Storage required')
        archive = lease / name
        with archive.open('xb') as output:
            subprocess.run([*SSH, command], stdout=output, check=True)
        check(sha(archive) == pin, 'unexpected server runtime')
        ROOT.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as output, archive.open('rb') as source:
            shutil.copyfileobj(source, output)
    check(sha(target) == pin, 'unexpected local runtime')
    print(target, target.stat().st_size, pin)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--image', action='store_true')
    parser.add_argument('--private', action='store_true')
    args = parser.parse_args()
    if args.image:
        stage_image()
    if args.private:
        stage_private('private.tar', EXPORT, ARCHIVE)
        stage_private('markers.tar', MARKER_EXPORT, MARKERS)
    print(IMAGE, image())
