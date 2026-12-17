"""Compile PS3 development executables from the staged Demo Disc gameplay module."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUTPUT = ROOT.parent/'builds/helengine-ps3/ps3/harness/iteration'
PAIR = OUTPUT.parent/'pair'
PRESET = OUTPUT/'kit'
ELF = 'helengine_ps3.elf'
SELF = 'helengine_ps3.self'
FAKE = 'helengine_ps3.fake.self'
MAP = 'helengine_ps3.map'
LOCK = ROOT/'toolchain-lock.json'
IMAGE = json.loads(LOCK.read_bytes())['ResolvedImage']['ImageId']
MODULE = Path('assets/codebase/Harness')
DESERIALIZER = 'GeneratedRuntimeHarnessSceneComponentDeserializer.cpp'
GENERATED = [name+ext for name in ('HarnessSceneComponent','HarnessState') for ext in ('.cpp','.hpp')]


def sha(path):
    """Fingerprint exact binary inputs and outputs without normalizing line endings."""
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def tree(folder):
    """Collect source hashes for staging, rejecting links to other trees."""
    result = {}
    for f in sorted(folder.rglob('*')):
        if f.is_symlink():
            raise ValueError(f'linked input {f.name}')
        if f.is_file():
            result[f.relative_to(folder).as_posix()] = sha(f)
    if not result:
        raise ValueError(f'empty input {folder}')
    return result


def slot_dir():
    """Allocate a Docker mount inside the caller's private Sweet lease."""
    base = Path(os.environ['HELWORKS_SWEET_TEMP'])
    if base.parent != Path('C:/sweet-temp') or base.resolve(strict=True) != base:
        raise ValueError('expected a verified Sweet Storage lease')
    folder = Path(tempfile.mkdtemp(dir=base, prefix='psl1ght-'))
    (folder/'ram').mkdir()
    (folder/'edit').mkdir()
    return folder


def inventory(core):
    """Read the CLI unity include order as a manifest for two harness-owned units."""
    fixed = []
    game = []
    for line in (core/'helengine_core_unity.cpp').read_text(encoding='utf-8-sig').splitlines():
        if not line.strip() or line.startswith('//'):
            continue
        found = re.fullmatch(r'#include "([a-zA-Z0-9_/-]+\.cpp)"', line)
        if not found or not (core/found[1]).is_file():
            raise ValueError(f'unexpected unity member {line[:100]}')
        file = found[1]
        if file in GENERATED or file == DESERIALIZER:
            game.append(file)
        else:
            fixed.append(file)
    if not fixed or len(set(fixed+game)) != len(fixed+game):
        raise ValueError('empty or duplicate unity entries')
    if set(game) != {DESERIALIZER, 'HarnessSceneComponent.cpp', 'HarnessState.cpp'}:
        raise ValueError('incomplete Harness module')
    return {'engine.cpp': fixed, 'gameplay.cpp': game}


def inputs():
    """Capture all fixed native sources, manifests, SDK identity and build rules."""
    core = PAIR/'A/generated-core'
    return dict(core=tree(core), units=inventory(core), src=tree(ROOT/'src'),
                content=tree(PAIR/'A/staged-content'), image=IMAGE,
                shaders=tree(ROOT/'shaders'), lock=sha(LOCK),
                make=sha(ROOT/'Makefile'), rules=sha(HERE/'session.mk'))


def stage(folder, probe=None):
    """Archive unmodified generated files alongside independent harness translation units."""
    fixed = inputs()
    core = PAIR/'A/generated-core'
    with tarfile.open(folder/'source.tar', 'w') as archive:
        archive.add(ROOT/'src', 'src')
        for name in ['session.mk','prefix.hpp']:
            archive.add(HERE/name, name)
        archive.add(ROOT/'Makefile','Makefile')
        archive.add(ROOT/'shaders','shaders')
        if probe:
            archive.add(probe, 'probe.cpp')
        archive.add(core, 'generated')
        archive.add(core/DESERIALIZER, 'game/'+DESERIALIZER)
        for name, sources in fixed['units'].items():
            prefix = 'game/' if name == 'gameplay.cpp' else 'generated/'
            data = ''.join(f'#include "{prefix}{file}"\n' for file in sources).encode()
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    if fixed != inputs():
        raise RuntimeError('source changed while staging')
    return fixed


def command(folder, mode, full=False, incremental=False):
    """Run only the pinned local PSL1GHT image with private tmpfs and no network."""
    toolkit = json.loads(LOCK.read_bytes())['ShaderToolkit']
    cg = ROOT/toolkit['MountSource']
    if sha(cg/toolkit['LibraryPath']) != toolkit['LibCgSha256']:
        raise ValueError('unexpected NVIDIA Cg library')
    script = 'quick.sh' if incremental else 'worker.sh'
    (folder/'worker.sh').write_bytes((HERE/script).read_bytes().replace(b'\r\n', b'\n'))
    if incremental:
        shutil.copyfile(HERE/'quick.mk',folder/'quick.mk')
    return ['docker','run','-i','--rm','--read-only','--network=none','--pull=never','--cpus=2','--memory=4g',
            '-v', f'{folder}:/slot','--tmpfs','/slot/ram:rw,exec,size=2g',
            '-v', f"{cg}:{toolkit['MountTarget']}:ro",
            '-e',f'FULL={int(full)}','--entrypoint','/bin/sh', IMAGE, '/slot/worker.sh', mode]


def tail(file):
    """Limit native failure details emitted to the caller."""
    if not file.exists():
        return 'missing worker log'
    return file.read_bytes()[-1900:].decode(errors='replace')


def prepare(kit=PRESET):
    """Build the platform, catalog, startup manifest and engine."""
    start = perf_counter()
    folder = slot_dir()
    snapshot = stage(folder)
    print('Building fixed objects in', folder, flush=True)
    result = subprocess.run(command(folder,'prepare'), stdin=subprocess.DEVNULL)
    if result.returncode:
        raise RuntimeError(tail(folder/'fixed.log'))
    if inputs() != snapshot:
        raise RuntimeError('PS3 inputs changed during compilation')
    with tarfile.open(folder/'fixed.tar') as archive:
        objects = archive.extractfile('build/objects.txt').read().decode().splitlines()
        if 'build/engine.o' not in objects or len(objects) != len(set(objects)):
            raise ValueError('expected unique objects including the generated engine')
        if any(not archive.getmember(obj).size for obj in objects):
            raise ValueError('empty object')
    kit.mkdir(parents=True,exist_ok=True)
    for name in ['fixed.log','fixed.tar']:
        shutil.copyfile(folder/name, kit/name)
    report = dict(inputs=snapshot, objects=objects, setup_s=perf_counter()-start,
                  sha256=sha(kit/'fixed.tar'))
    (kit/'manifest.json').write_text(json.dumps(report, indent=2)+'\n')
    print('Built', len(objects), 'objects in', round(report['setup_s'],3), 's', flush=True)


def install(source, destination, hashes):
    """Recreate the official /app_home/USRDIR/content tree and reject stale files."""
    target = destination/'USRDIR/content'
    shutil.copytree(source,target,dirs_exist_ok=True)
    if tree(target) != hashes:
        raise ValueError('content differs from frozen CLI assets')


def inspect(image, executable, fake):
    """Bind the gameplay symbols to both SDK products."""
    sys.path.insert(0,str(HERE.parent/'disc'))
    from ps3_package import check
    if not all(key in image for key in (b'HarnessSceneComponent', b'HarnessState')):
        raise ValueError('missing gameplay symbols')
    return check(image, executable, fake)


class Compiler:
    """Hold one isolated PSL1GHT worker across gameplay builds."""

    def __init__(self, kit=PRESET, *, rom_only=False, probe=None, incremental=False):
        """Validate the pinned engine archive and optional separate instrumentation TU."""
        self.slot = slot_dir()
        self.rom_only = rom_only
        self.products = [ELF, FAKE] if incremental else [SELF, ELF, FAKE]
        if not rom_only and not incremental:
            self.products.append(MAP)
        snapshot = stage(self.slot, probe)
        meta = json.loads((kit/'manifest.json').read_bytes())
        if snapshot != meta['inputs']:
            raise ValueError('PS3 kit changed, rebuild it')
        shutil.copyfile(kit/'fixed.tar', self.slot/'fixed.tar')
        if sha(self.slot/'fixed.tar') != meta['sha256']:
            raise ValueError('corrupt PS3 kit')
        self.content = snapshot['content']
        install(PAIR/'A/staged-content', self.slot,self.content)
        self.cmd = command(self.slot, 'session', not rom_only and not incremental, incremental)

    def __enter__(self):
        """Start the container and wait until the invariant templates are ready."""
        self.worker = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        if self.worker.stdout.readline().strip() != b'ready':
            self.close()
            raise RuntimeError(tail(self.slot/'warm.log'))
        return self
    def close(self):
        """Signal end of input and wait for the automatic Docker teardown."""
        self.worker.stdin.close()
        self.worker.wait(timeout=30)
        self.worker.stdout.close()

    def __exit__(self, *exc):
        """Release the resident process on normal completion or failure."""
        self.close()

    def build(self,index,emitted):
        """Submit four immutable generated files and return the reusable result slot."""
        start = perf_counter()
        if type(index) is not int or index < 0:
            raise ValueError('invalid edit number')
        for name in GENERATED:
            shutil.copyfile(emitted/name,self.slot/'edit'/name)
        request = f'{index}\n'.encode()
        self.worker.stdin.write(request)
        self.worker.stdin.flush()
        if self.worker.stdout.readline() != request:
            raise RuntimeError(tail(self.slot/'log'))
        hashes = {'game/'+name:sha(emitted/name) for name in GENERATED}
        for name in self.products:
            hashes[name] = sha(self.slot/name)
        normal = (self.slot/SELF).read_bytes() if SELF in self.products else None
        self.layout = inspect((self.slot/ELF).read_bytes(), normal, (self.slot/FAKE).read_bytes())
        received = {}
        for line in (self.slot/'hashes').read_text().splitlines():
            digest, name = line.split()
            received[name] = digest
        if hashes != received:
            raise ValueError('PS3 transfer digest mismatch')
        before, compiled, linked, done = map(float,(self.slot/'phases').read_text().split())
        self.timing = dict(compile_s=compiled-before, link_s=linked-compiled,
                           pack_s=done-linked, native_s=perf_counter()-start)
        return self.slot


def require_pair():
    """Reject a B project with any native changes outside gameplay."""
    a,b = [tree(PAIR/v/'generated-core') for v in 'AB']
    if tree(PAIR/'A/staged-content') != tree(PAIR/'B/staged-content'):
        raise ValueError('staged PS3 content differs between variants')
    ignored = {*GENERATED, 'cpp-conversion-report.json','generated_windows_handoff.cmake'}
    changed = {name for name in a.keys() | b.keys() if a.get(name) != b.get(name)}
    if changed - ignored:
        raise ValueError('unexpected native difference '+str(sorted(changed-ignored))[:300])


def run(args):
    """Compile a sequence in one session and retain evidence outside the repository."""
    from contextlib import nullcontext
    kit = PRESET
    start = perf_counter()
    if not args.managed and any(v not in ('A','B') for v in args.variants):
        raise ValueError('C# source directories require --managed')
    dest = OUTPUT/('managed' if args.managed else 'native')
    dest.mkdir(parents=True, exist_ok=True)
    converter = nullcontext()
    if args.managed:
        sys.path.insert(0,str(HERE.parent/'prepare'))
        import gameplay
        converter = gameplay.Compiler()
    if 'B' in args.variants:
        require_pair()
    session = {name:sha(HERE/name) for name in ['prefix.hpp','session.mk','worker.sh']}
    if args.incremental:
        if not args.managed:
            raise ValueError('use --managed for debug-only updates')
        del session['worker.sh']
        session.update({name:sha(HERE/name) for name in ['quick.sh','quick.mk']})
    with Compiler(kit,rom_only=args.rom_only,incremental=args.incremental) as native, converter as worker:
        setup = perf_counter()-start
        seen = {}
        for index,variant in enumerate(args.variants):
            known = variant in ('A','B')
            source = PAIR/variant/MODULE if known else Path(variant)
            before = tree(source)
            begin = perf_counter()
            emitted = worker.build(index,source) if worker else PAIR/variant/'generated-core'
            if worker and known:
                gameplay.check_reference(emitted,variant)
            generated = perf_counter()
            result = native.build(index,emitted)
            ready = perf_counter()
            digest = sha(result/FAKE)
            signature = json.dumps(before, sort_keys=True)
            if before != tree(source) or seen.setdefault(signature,digest) != digest:
                raise RuntimeError('unstable input or fake SELF')
            if known:
                slot = {'A':'00','B':'01'}[variant]
                if worker:
                    for name in (FAKE, ELF):
                        if sha(OUTPUT/'native'/slot/name) != sha(result/name):
                            raise ValueError(f'{name} differs from native build for {variant}')
            folder = dest/(f'{index:02d}' if worker else slot)
            folder.mkdir(exist_ok=True)
            for name in [*native.products,'log']:
                shutil.copyfile(result/name,folder/name)
            install(result/'USRDIR/content', folder,native.content)
            if not known:
                for name in ['HarnessSceneComponent.cs','HarnessState.cs']:
                    shutil.copyfile(source/name,folder/name)
                    if sha(folder/name) != before[name]:
                        raise ValueError('edit changed during retention')
            info = dict(variant=variant if known else source.name, fake_sha256=digest,
                        self_sha256=sha(folder/SELF) if SELF in native.products else None,
                        elf_sha256=sha(folder/ELF),
                        setup_s=setup, codegen_s=generated-begin if worker else None,
                        edit_to_self_s=ready-begin, **native.timing)
            print(json.dumps(info),flush=True)
            info.update(inputs=before, generated={name:sha(emitted/name) for name in GENERATED},
                        session=session, kit=sha(kit/'manifest.json'), layout=native.layout,
                        content=native.content, managed=args.managed, products={name:sha(folder/name) for name in native.products})
            (folder/'receipt.json').write_text(json.dumps(info,indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare',action='store_true',help='build a new kit using CLI A')
    parser.add_argument('--incremental',action='store_true',help='only build ELF and debug SELF during managed edits')
    parser.add_argument('--rom-only',action='store_true',help='export SELF and ELF for each edit')
    parser.add_argument('--managed',action='store_true',help='start from C# in a resident converter')
    parser.add_argument('variants',nargs='*',help='A, B or an edited Harness directory')
    options = parser.parse_args()
    if options.prepare:
        prepare(PRESET)
    if options.variants:
        run(options)
    elif not options.prepare:
        parser.error('provide --prepare or one or more variants')
