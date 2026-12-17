"""Run the official Windows build CLI on an isolated, routed A/B project."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

REPO = Path(__file__).resolve().parents[3]
BUILDS = REPO.parent/'builds'
PAIR = BUILDS/'helengine-ps3/ps3/harness/pair'
SCENES = 'DemoDiscMainMenu;harness-code'
SETTINGS = 'settings/platform.ps3.json'
MANAGED = PAIR.parent/'managed'


def profile():
    """Resolve the blank PS3 profile selectors in the private copies of the Demo Disc."""
    doc = json.loads((Path('C:/dev/helprojs/demodisc')/SETTINGS).read_bytes())
    doc['build']['selectedBuildProfileId'] = 'debug'
    doc['graphics']['selectedGraphicsProfileId'] = 'ps3-standard'
    doc['codegen']['selectedCodegenProfileId'] = 'default'
    return json.dumps(doc, indent=2).encode()


def lease():
    """Confine all intermediate CLI inputs and outputs to this agent's verified lease."""
    root = Path(os.environ['HELWORKS_SWEET_TEMP'])
    if root.parent != Path('C:/sweet-temp') or root.resolve(strict=True) != root:
        raise ValueError('expected verified Sweet Storage lease')
    return root


def run(root, variant):
    """Build a routed Demo Disc variant using the official PS3 builder through its content stage."""
    base = lease()
    if root.resolve(strict=True).parent != base:
        raise ValueError('expected a project inside the private lease')
    prepared = json.loads((root/'prepared.json').read_bytes())
    if prepared['scenes'] != SCENES:
        raise ValueError('unexpected scene pair')
    work = root/variant
    (work/'game'/SETTINGS).write_bytes(profile())
    project = work/'game/project.heproj'
    version = json.loads(project.read_bytes())['requiredEngineVersion']
    registry = work/'registry'
    registry.mkdir(exist_ok=True)
    builder = base/'managed/bin/helengine.ps3.builder/debug/helengine.ps3.builder.dll'
    setting = dict(engineVersion=version, platformId='ps3', displayName='PlayStation 3',
                   builderAssemblyPath=str(builder.resolve(strict=True)), playerSourceRootPath=str(REPO),
                   generatedCoreCppRootPath='', pluginManifestPath='')
    (registry/'platforms.json').write_text(json.dumps(dict(platforms=[setting])), encoding='utf8')
    cli = work/'cli'
    if not cli.exists():
        shutil.copytree(BUILDS/'helengine-ps1/ps1/cd/managed/bin/helengine.buildcli/debug', cli,
                        ignore=shutil.ignore_patterns('codegen'))
        shutil.copytree(BUILDS/'helengine-ps1/code-loop/managed/bin/helengine.buildcli/debug/codegen', cli/'codegen')
    (work/'shader-work').mkdir(exist_ok=True)
    env = dict(os.environ, HELENGINE_PS3_SHADER_WORK_ROOT=str(work/'shader-work'),
               TEMP=str(base), TMP=str(base), TMPDIR=str(base), DOTNET_CLI_HOME=str(base),
               HELENGINE_ENGINE_USER_SETTINGS_ROOT=str(registry),
               HELENGINE_SOURCE_ROOT=str(REPO.parent/'helengine'), HELENGINE_PS3_REPOSITORY_ROOT=str(REPO),
               HELENGINE_BUILD_WORKSPACE_ROOT=str(work/'workspace'),
               HELENGINE_BUILD_CACHE_ROOT=str(work/'cache'), HELENGINE_BUILD_CONFIGURATION='Debug',
               HELENGINE_BUILD_PROFILE='debug', MSBUILDDISABLENODEREUSE='1', DOTNET_CLI_USE_MSBUILD_SERVER='0',
               DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_PROCESSOR_COUNT='2', UseArtifactsOutput='true',
               UseSharedCompilation='false', ArtifactsPath=str(work/'artifacts'), NuGetAudit='false',
               RestoreSources=str(Path.home()/'.nuget/packages'), NUGET_PACKAGES=str(Path.home()/'.nuget/packages'),
               PYTHONDONTWRITEBYTECODE='1')
    # Restrict this CLI invocation to content and catalog generation. The native worker owns packaging.
    env['HELENGINE_PS3_POWERSHELL'] = 'ps3-content-only-unavailable.exe'
    if shutil.which(env['HELENGINE_PS3_POWERSHELL']):
        raise RuntimeError('unexpected native launcher in PATH')
    command = ['dotnet', cli/'helengine.buildcli.dll', '--default-font-source', 'C:/Windows/Fonts/arial.ttf',
               '--project', project, '--scenes='+SCENES, '--build', 'ps3', '--build-profile', 'debug',
               '--output', work/'output']
    log = work/'build.log'
    with log.open('wb') as stream:
        result = subprocess.run(command, env=env, cwd=REPO, stdout=stream, stderr=subprocess.STDOUT)
    tail = log.read_text(errors='replace')[-6000:]
    if (result.returncode == 0 or '[build] Stage Content 1/1' not in tail
            or '[build] Build Native SELF 0/1' not in tail
            or "An error occurred trying to start process 'ps3-content-only-unavailable.exe'" not in tail):
        raise RuntimeError(tail)
    print('PS3 content staged. Native compilation is a separate step.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('variant', choices=['A','B'])
    args = parser.parse_args()
    run(args.root, args.variant)
