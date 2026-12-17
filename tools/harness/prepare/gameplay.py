"""Use the shared Roslyn hot session with the actual PS3 conversion options."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import tempfile

from ps3_converter import PS3Converter
from stage import REPO, PAIR, MANAGED, lease

TOOL = REPO.parent/'builds/helengine-ps1/code-loop/managed/bin/helengine.buildcli/debug/codegen/codegen.exe'
CATALOG = REPO.parent/'helengine/engine/helengine.editor/codegen/features/helengine-feature-catalog.json'
MODULE = Path('assets/codebase/Harness')
TYPES = ('HarnessSceneComponent', 'HarnessState')
GENERATED = tuple(name + ext for name in TYPES for ext in ('.cpp', '.hpp'))
GAIN = re.compile(rb'(?m)^        public const uint CodeGain = ([0-9]+)u;')


@contextmanager
def Compiler():
    """Keep a single Roslyn worker and its emitted directories alive for the session."""
    with tempfile.TemporaryDirectory(dir=lease(), prefix='ps3-worker-') as work:
        with session(Path(work), MANAGED, PAIR/'A'/MODULE) as compiler:
            yield compiler


@contextmanager
def session(root, profile, initial):
    """Use the retained profile and two isolated source files to start a warmed worker."""
    shutil.copytree(profile, root, dirs_exist_ok=True)
    sources = root/'sources'
    sources.mkdir()
    shutil.copyfile(root/'GlobalUsings.g.cs', sources/'GlobalUsings.g.cs')
    names = ('HarnessState.cs', 'HarnessSceneComponent.cs')
    for name in names:
        shutil.copyfile(initial/name, sources/name)
    options = [item for item in (profile/'options.txt').read_text().splitlines()
               if not item.startswith('load-native-runtime-metadata=')]
    options.append('load-native-runtime-metadata=false')
    env = dict(os.environ, NUGET_PACKAGES=str(Path.home()/'.nuget/packages'), NuGetAudit='false',
               RestoreSources=str(Path.home()/'.nuget/packages'), DOTNET_PROCESSOR_COUNT='2',
               UseSharedCompilation='false')
    with PS3Converter(root/'Harness.csproj', TOOL, CATALOG, env, options, gameplay_only=True) as worker:
        compiler = Gameplay(worker, sources)
        check_reference(compiler.build(0, initial), 'A')
        yield compiler


def check_reference(output, variant):
    """Require all four units to match the official CLI without modifying generated code."""
    for name in GENERATED:
        if (output/name).read_bytes() != (PAIR/variant/'generated-core'/name).read_bytes():
            raise ValueError(f'{name} differs from CLI {variant}')


class Gameplay:
    """Reject edits requiring additional runtime features or a different generated ABI."""

    def __init__(self, worker, sources):
        """Bind the session to a private Harness source directory."""
        self.worker = worker
        self.sources = sources
        self.calls = 0
        self.contract = None

    def build(self, index, sources):
        """Convert one snapshot, verify its headers and return untouched C++ products."""
        if type(index) is not int or index < 0:
            raise ValueError('invalid edit number')
        sources = Path(sources).resolve(strict=True)
        names = {kind+'.cs' for kind in TYPES}
        if {p.relative_to(sources).as_posix() for p in sources.rglob('*.cs')} != names:
            raise ValueError('expected exactly two Harness sources')
        snapshot = {name: (sources/name).read_bytes() for name in names}
        gain, = GAIN.findall(snapshot['HarnessSceneComponent.cs'])
        for name, data in snapshot.items():
            (self.sources/name).write_bytes(data)
        self.calls += 1
        output = self.sources.parent/f'edit-{index}-{self.calls}'
        report = self.worker.convert(output)['report']
        contract = {key: report[key] for key in ('assemblyName', 'emittedTypeCount', 'activeProfiles',
                                                'buildFeatures', 'registeredRuntimeRequirements')}
        if self.contract is not None and contract != self.contract:
            raise ValueError('changed runtime requirements need a full PS3 build')
        if any((sources/name).read_bytes() != data for name, data in snapshot.items()):
            raise RuntimeError('source changed during conversion')
        for kind in TYPES:
            name = kind+'.hpp'
            expected = (PAIR/'A/generated-core'/name).read_bytes()
            actual = (output/name).read_bytes()
            if kind == 'HarnessSceneComponent':
                expected = expected.split(b'CodeGain = 3U;')
                actual = actual.split(b'CodeGain = '+gain+b'U;')
                if len(expected)!=2:
                    raise ValueError('invalid baseline CodeGain')
            if actual != expected:
                raise ValueError(f'changed interface {name} requires a full PS3 build')
        self.contract = contract
        return output


if __name__ == '__main__':
    from time import perf_counter
    with Compiler() as worker:
        for index, variant in enumerate('ABA'):
            start = perf_counter()
            emitted = worker.build(index, PAIR/variant/MODULE)
            check_reference(emitted, variant)
            print(variant, round((perf_counter()-start)*1000), 'ms, all four files match CLI')
