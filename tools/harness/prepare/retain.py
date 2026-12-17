"""Retain source evidence and the exact CLI-staged PS3 inputs."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import shutil
import subprocess
import sys
from stage import PAIR, REPO, SCENES, SETTINGS, lease


def sha(path):
    """Hash complete files, including large raw images, without retaining their data."""
    h = sha256()
    with path.open('rb') as stream:
        while data := stream.read(1024*1024):
            h.update(data)
    return h.hexdigest()


def tree(folder):
    """Map each staged path to its byte-level identity."""
    files = {item.relative_to(folder).as_posix(): sha(item) for item in sorted(folder.rglob('*')) if item.is_file()}
    if not files:
        raise ValueError('empty directory')
    return files


HARNESS = REPO.parent/'helengine-ps1/tools/harness/ps1-code/menu-route'
sys.path.insert(0, str(HARNESS))
import prepare


def require(ok, message):
    """Reject an untrusted, stale or incomplete input."""
    if not ok:
        raise ValueError(message)


def git(root, *args):
    """Identify the checkout used to produce the pair."""
    return subprocess.check_output(['git','-C',root,*args], text=True).strip()


def retain(src, dst):
    """Publish a file only to a fresh path or verify an identical existing one."""
    require(src.is_file() and not src.is_symlink(), 'invalid artifact')
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        with src.open('rb') as r, dst.open('xb') as w:
            shutil.copyfileobj(r, w)
    require(sha(src) == sha(dst), 'different artifact ' + dst.name)


def check_manifest(folder, version):
    """Bind the PS3 startup path and scene catalog to staged payloads."""
    runtime = folder/'generated-core/runtime'
    content = folder/'staged-content'
    startup = (runtime/'runtime_startup_manifest.cpp').read_text()
    catalog = (runtime/'runtime_scene_catalog_manifest.cpp').read_text()
    scenes = re.findall(r'\{ "([^"]+)", "([^"]+)" \}', catalog)
    expected = SCENES.split(';')
    require([name for name,_ in scenes]==expected, 'wrong scene order')
    require('kRuntimePlatformName[] = "ps3";' in startup and
            f'kRuntimeStartupSceneRelativePath[] = "{scenes[0][1]}";' in startup, 'wrong startup')
    native = (folder/'generated-core/ps3_runtime_scene_catalog.cpp').read_text()
    require('kStartupSceneId[] = "DemoDiscMainMenu";' in native and
            re.findall(r'\{"([^"]+)", "([^"]+)"\}', native) == scenes, 'wrong PS3 native scene catalog')
    shader_header = (folder/'generated-core/ps3_renderer_shaders.hpp').read_text()
    shaders = re.findall(r'Batch(Textured|RoundedShape)ShaderPath\[\] = "([^"]+)";', shader_header)
    require([role for role,_ in shaders] == ['Textured','RoundedShape'] and
            len({name for _,name in shaders}) == 2, 'wrong PS3 shader variants')
    for _,name in scenes + shaders:
        require((content/name).is_file() and (content/name).resolve().is_relative_to(content),
                'missing staged scene or shader')


def staged(root, version):
    """Check the official catalog and copy the exact inputs consumed by Docker."""
    work = root/version
    dest = PAIR/version
    cache, = (work/'cache/v2').glob('*/b/ps3/Debug/debug')
    core = cache/'generated-core'
    require((core/'helengine_core_unity.cpp').is_file(), 'missing generated core')
    content = cache/'build-graph/builder/ps3-authored-content'
    for source, name in [(core, 'generated-core'), (content, 'staged-content')]:
        if not (dest/name).exists():
            shutil.copytree(source, dest/name)
        require(tree(source) == tree(dest/name), 'staged artifact changed')
    check_manifest(dest,version)
    files = [SETTINGS, prepare.MENU, prepare.RUNTIME, *prepare.sources.PINNED]
    for key in files:
        retain(work/'game'/key, dest/key)
    retain(work/'build.log',dest/'stage.log')
    return dest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('variant', choices=['A','B'])
    args = parser.parse_args()
    require(args.root.resolve(strict=True).parent == lease(), 'private project required')
    print(staged(args.root, args.variant))
