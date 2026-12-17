"""Private RPCS3 experiment. Only the final numeric receipt leaves tmpfs."""
import contextlib
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys
from time import monotonic_ns

from session import (EXE, GAME, SERVER, Mcp, attest, build_info, environment, require,
                     validate, references)
from pause_collect import navigate, state

REGION = 'elapsed_checkpoint'
BASE = Path('/private')


def probe(client, owner):
    """Compare the register with independent VM reads before and after each edit."""
    def call(name, args, *, reject=False):
        reply, failed, _ = client.call(name, args, ok=False, timeout=480)
        require(failed is reject, name+' unexpected result')
        if reject:
            require(reply['error']['code'] == 'emulator_error', name+' unrelated refusal')
        return reply

    def boundary(frame):
        s = call('status', {})
        require(state(s, owner) == (frame, 'frozen'), 'wrong stop')
        return s

    def read(kind, address, size):
        r = call('read_memory', dict(memory_type=kind, address=address, length=size))
        data = bytes.fromhex(r['hex'])
        require((r['memory_type'], r['address'], r['length'], len(data)) ==
                (kind, address, size, size), 'memory receipt')
        return data

    def write(data, *, reject=False):
        r = call('write_memory', dict(memory_type=REGION, address=0, hex=data.hex()), reject=reject)
        if not reject:
            require(r['written'] == len(data) and r['memory_type'] == REGION, 'write receipt')

    def cpu():
        return call('get_state', {'cpu': 'ppu0'})['state']

    require(boundary(0)['boundary'] == 'pre_first_instruction', 'wrong entry')
    navigate(call, owner, 'boot', 0, 1)
    navigate(call, owner, 'menu', 1, 125)
    navigate(call, owner, 'scene', 125, 260)
    s = boundary(260)
    obs = s['ppu_observation']
    address = obs['core'] + 0x210
    signature = sha256(owner[0].encode()).hexdigest().encode()
    values = [s['ppu_pause_epoch'], 260, s['guest_time']['ticks80MHz'], obs['serial'], address]
    expected = signature + struct.pack('>5Q', *values) + bytes.fromhex(obs['elapsedBE'])*2
    baseline = cpu()
    saved = read(REGION, 0, 120)
    require(saved == expected, 'wrong register snapshot')
    changed = saved[:-1]+bytes([saved[-1] ^ 1])

    def verify(record):
        require(read(REGION, 0, 120) == record and read('vm', address, 8) == record[-8:],
                'different VM value')
        stop = boundary(260)
        require(stop['ppu_pause_epoch'] == values[0] and stop['guest_time'] == s['guest_time']
                and stop['ppu_observation'] == obs and cpu() == baseline, 'drift during edit')

    verify(saved)
    for offset in (0, 71, 79, 87, 95, 103, 111, 119):
        bad = bytearray(changed)
        bad[offset] ^= 2
        write(bad, reject=True)
        verify(saved)
    for _ in range(2):
        write(changed)
        verify(changed)
        write(changed, reject=True)
        verify(changed)
        write(saved)
        verify(saved)
    navigate(call, owner, 'advance', 260, 261)
    after = boundary(261)
    require(after['ppu_pause_epoch'] > values[0] and after['guest_time']['ticks80MHz'] > values[2],
            'stalled after restore')
    fresh = read(REGION, 0, 120)
    write(changed, reject=True)
    require(read(REGION, 0, 120) == fresh, 'stale edit changed next stop')
    navigate(call, owner, 'advance', 261, 262)
    boundary(262)
    return dict(frame=260, nextFrame=262, restoredBytes=8, cycles=2, rejections=11,
                registerSha256=sha256(saved).hexdigest(), qualification=False)


def run():
    require(Path('/.dockerenv').is_file() and os.getuid() == 1000 and
            {p.name for p in Path('/sys/class/net').iterdir()} == {'lo'}
            and not Path('/dev/snd').exists() and os.sched_getaffinity(0) == {0, 1, 4, 5}
            and not any(k in os.environ for k in ('XAUTHORITY', 'PULSE_SERVER', 'WAYLAND_DISPLAY')),
            'isolation')
    digest = os.environ['PS3_PROBE_SHA256']
    build = build_info(Path('/build.json').read_bytes(), digest)
    references()
    validate(digest)
    (BASE/'cache').mkdir(mode=0o700)
    os.sched_setaffinity(0, {0, 1})
    client = Mcp(str(SERVER), environment(BASE), str(BASE/'diag'))
    try:
        os.sched_setaffinity(0, {5})
        start = monotonic_ns()
        client.call('bootstrap')
        launch, _, _ = client.call('launch', dict(system='ps3', name='ps3_session',
                                 content_path=str(GAME), start_frozen=True))
        lid = launch['launch_id']
        try:
            info = attest(launch, client.proc.pid, build, digest, os.environ['DISPLAY'], start)
            result = probe(client, (lid, info['pid'], build))
        finally:
            ack, _, _ = client.call('stop', {'launch_id': lid})
            require(ack['stopped'] is True and ack['launch_id'] == lid
                    and ack['processes']['completed'] is True, 'teardown')
        validate(digest)
        return dict(result, build=build, executable=digest, stopped=True)
    finally:
        client.close()


if __name__ == '__main__':
    # Mcp.call also logs argument bytes. Keep all requests and guest data in private tmpfs.
    with (BASE/'private.log').open('x') as stream, contextlib.redirect_stdout(stream):
        receipt = run()
    print(json.dumps(receipt, sort_keys=True))
