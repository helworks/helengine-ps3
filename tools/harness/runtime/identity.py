"""Verify the executable, profile and private display used by the PS3 collector."""
import hashlib
import json
from pathlib import Path
import re

MCP_SHA = '71a52083f6186a5a9d7d8b3c48563105e4ddd104e35c6066058762ce30f162ac'
HOST_SHA = 'a250b3c2ad421676500a398d7e2bc7053ac84d4812e7b87f8784057ccf571888'
GAME_SHA = '7bdb2ae1c6f3fd765a2d413f23a5c4b9eda58e1f2fe5eb58a3f7fb4ce42a1af5'
ROOT = Path('/home/helena/dev/helworks-emu')
GAME = ROOT / 'games/ps3/menu/helengine_ps3.self'
ADAPTER = ROOT / 'emucap/adapters/rpcs3'
EXE = ADAPTER / 'work/rpcs3/build-emucap/bin/rpcs3'
HOST = ADAPTER / 'work/build/emucap-rpcs3-host'
SERVER = ROOT / 'build/candidates/emucap-mcp-d1d301c/emucap-mcp'


def require(value, reason):
    """Reject malformed runtime evidence even when Python assertions are disabled."""
    if not value:
        raise ValueError(reason)


def sha(path):
    """Hash the file opened by the kernel, including live /proc executable references."""
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def build_info(raw, expected):
    """Check the output of the private VM census build against the approved binary digest."""
    data = json.loads(raw)
    require(set(data) == {'build', 'sha256'} and re.fullmatch('[a-f0-9]{64}', expected)
            and data['sha256'] == expected
            and re.fullmatch('ps3vm-[a-f0-9]{12}@rpcs3-2d103407f871', data['build']), 'probe build identity')
    return data['build']


def profile(raw):
    """Reject duplicate or changed values of the pinned PPU and presentation settings."""
    lines = raw.decode().splitlines()
    for token in ('  PPU Decoder: Recompiler (LLVM)', '  PPU Threads: 1',
                  '  Max CPU Preempt Count: 0', '  Frame limit: "Off"'):
        key = token.split(':', 1)[0] + ':'
        require([line for line in lines if line.startswith(key)] == [token], key)
    return hashlib.sha256(raw).hexdigest()


def owner(launch):
    """Resolve the frozen PS3 generation before the first instruction can run."""
    lid = launch['launch_id']
    ri = launch['runtime_instance']
    pid = ri['emulator_pid']
    require(type(lid) is str and re.fullmatch('launch-[a-z0-9-]+', lid)
            and type(pid) is int and pid > 0 and ri['launch_id'] == lid
            and ri['start_frozen'] is True and launch['launched'] is True
            and ri['content'] == str(GAME), 'launch binding')
    return lid, pid


def attest(launch, mcp_pid, build, expected, display, start):
    """Bind the actual RPCS3, launcher, MCP and generated configuration to one session."""
    lid, pid = owner(launch)
    proc = Path('/proc') / str(pid)
    work = (proc / 'cwd').resolve(strict=True)
    require(work.is_relative_to('/private') or work.is_relative_to('/tmp'), 'non-private profile')
    config = profile((work / 'emucap-rpcs3.yml').read_bytes())
    require(sha(Path(launch['binary'])) == HOST_SHA and sha(proc / 'exe') == expected
            and sha(Path('/proc') / str(mcp_pid) / 'exe') == MCP_SHA, 'live binary mismatch')
    return dict(launchId=lid, pid=pid, build=build, emulatorSha256=expected,
                serverSha256=MCP_SHA, launcherSha256=HOST_SHA, contentSha256=GAME_SHA,
                configSha256=config, startFrozen=True, display=display,
                size=[1280, 720], bootstrapNs=start)
