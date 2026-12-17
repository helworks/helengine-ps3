"""Run the PS3 guest only in the offline harness container built by launch.sh."""
from contextlib import nullcontext
import os
from pathlib import Path
import re
import socket
import sys
from time import monotonic_ns, sleep

from identity import (EXE, GAME, GAME_SHA, HOST, HOST_SHA, MCP_SHA, ROOT, SERVER,
                      attest, build_info, require, sha)

sys.path[:0] = ['/collect', '/memory', '/free', '/capture', '/sampling']
from pause_collect import census, collect, mirror, partial, seal, threading, transport
from verify_r4 import write
from audit import references, witness
from mcpclient import Mcp

BASE = Path('/private')
MODE = os.environ['PS3_HARNESS_MODE']
OUT = BASE / MODE if MODE in ('pause','frames') else BASE


def validate(digest):
    """Require the approved game, asset, emulator and transport on both sides of the run."""
    for path, expected in ((EXE, digest), (HOST, HOST_SHA), (SERVER, MCP_SHA), (GAME, GAME_SHA)):
        require(sha(path) == expected, path.name)
    witness.verify_asset((GAME.parent / 'USRDIR/content/cooked/scenes/demodiscmainmenu.hasset').read_bytes())


def acquire(client, build, digest, display, recorder, mode, folder):
    """Bracket exactly one bootstrap, launch and stop, including failed collections."""
    call = transport(client, folder)
    start = monotonic_ns()
    call('bootstrap', {})
    launch = call('launch', dict(system='ps3', name='ps3_session',
                                 content_path=str(GAME), start_frozen=True))
    lid = launch['launch_id']
    try:
        info = attest(launch, client.proc.pid, build, digest, display, start)
        args = (call, (lid, info['pid'], build), folder, digest, sleep, monotonic_ns)
        if mode == 'warmup':
            first = call('status',{})
            require(first['frame']==0 and first['state']=='frozen','warmup entry')
            step = call('step',dict(count=1))
            require(step['frame']==step['completed']==1 and step['state']=='frozen','warmup step')
        elif mode in ('census','surface'):
            census(*args)
            if recorder is not None:
                recorder.bind(info['pid'])
                sleep(2)
        elif mode == 'pause':
            collect(*args, recorder)
        else:
            from collect_frames import collect as frames
            frames(*args, recorder, mode)
    finally:
        reply = call('stop', {'launch_id': lid})
        end = monotonic_ns()
        require(reply['stopped'] is True and reply['launch_id'] == lid
                and reply['processes']['completed'] is True, 'teardown')
    write(folder / 'runtime.json', dict(info, stopped=True, stopNs=end))


def environment(folder):
    """Use ephemeral cache, writable profile and sockets private to this generation."""
    for name in ('runtime', 'machine', 'qt-tmp', 'diag'):
        (folder / name).mkdir(mode=0o700)
    env = dict(os.environ, EMUCAP_REPO_ROOT=str(ROOT / 'emucap'),
               EMUCAP_NATIVE_RUNTIME_DIR=str(folder / 'runtime'), EMUCAP_EMU_HOME=str(folder / 'machine'),
               EMUCAP_RPCS3_FIRMWARE=str(ROOT / 'firmware/ps3/installed'),
               EMUCAP_RPCS3_CACHE=str(BASE / 'cache'), EMUCAP_RPCS3_EXE=str(EXE),
               EMUCAP_RPCS3_PPU_DECODER='Recompiler (LLVM)', EMUCAP_RPCS3_DETERMINISTIC='1',
               EMUCAP_RPCS3_TIME_TRACE=str(folder / 'clock.log'), TMPDIR=str(folder / 'qt-tmp'))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        env['EMUCAP_PORT'] = str(sock.getsockname()[1])
    return env


def run(mode):
    """Share only the recording, pinned inputs and LLVM cache across clean boots."""
    display = os.environ['DISPLAY']
    require(mode in ('census', 'surface', 'pause', 'frames') and Path('/.dockerenv').is_file()
            and {n.name for n in Path('/sys/class/net').iterdir()} == {'lo'}
            and re.fullmatch(':[0-9]+', display) and not Path('/dev/snd').exists()
            and not any(key in os.environ for key in ('WAYLAND_DISPLAY', 'PULSE_SERVER', 'XAUTHORITY'))
            and os.getuid() == 1000 and os.nice(0) == 0, 'container isolation')
    digest = os.environ['PS3_PROBE_SHA256']
    build = build_info(Path('/build.json').read_bytes(), digest)
    references()
    validate(digest)
    cached = mode=='frames' and (BASE/'pause/hashes.json').is_file()
    (BASE/'cache').mkdir(mode=0o700,exist_ok=cached)
    if mode == 'frames':
        sys.path.insert(0,'/frames')
        from collect_frames import MODES, seal as seal_branch
        modes = MODES
    else:
        modes = (mode,)
    require(os.sched_getaffinity(0)=={0,1,4,5}, 'unexpected CPU allocation')
    os.sched_setaffinity(0,{5})
    if mode != 'census':
        from native import Recorder
        if mode in ('pause','frames') and not cached:
            # Compile once before acquisition. No process, machine profile, action or
            # observation from the warmup can appear in the recorded generations.
            warm = OUT/'warmup'
            warm.mkdir(mode=0o700)
            generation(warm,'warmup',build,digest,display,None)
            print('Warmup stopped. Starting a new recorded session.',flush=True)
        recording = Recorder(OUT, sessions=len(modes))
    else:
        recording = nullcontext()
    with recording as recorder:
        for branch in modes:
            folder = OUT
            if mode == 'frames':
                folder = OUT/branch
                folder.mkdir(mode=0o700)
            generation(folder, branch, build, digest, display, recorder)
    if mode == 'frames':
        for branch in modes:
            seal_branch(OUT/branch,branch)
    else:
        seal(OUT, census=(mode != 'pause'))


def generation(folder, mode, build, digest, display, recorder):
    """Create a new transport, mirror and machine profile for each launch."""
    env = environment(folder)
    if mode not in ('census','surface','warmup'):
        directory = folder / 'vm-video'
        directory.mkdir(mode=0o700)
        env['HELWORKS_PS3_VM_DIR'] = str(directory)
    done = threading.Event()
    watcher = threading.Thread(target=mirror, args=([folder / 'machine'], folder, done), daemon=True)
    # Keep encoder work off the guest CPUs during the long initial LLVM compile.
    os.sched_setaffinity(0, {0, 1})
    try:
        client = Mcp(str(SERVER), env, str(folder / 'diag'))
    finally:
        os.sched_setaffinity(0, {5})
    watcher.start()
    try:
        acquire(client, build, digest, display, recorder, mode, folder)
    finally:
        done.set()
        watcher.join()
        client.close()
        validate(digest)
    require(not (folder / 'tty-error.json').exists(), 'guest log mirror failed')


if __name__ == '__main__':
    try:
        run(MODE)
    except BaseException as exc:
        write(OUT / 'failure.json', dict(error=repr(exc), evidence=partial(OUT)))
        raise
