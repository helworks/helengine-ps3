"""Private R7 cross-launch checks. Only hashes and comparison counts leave tmpfs."""
from hashlib import sha256
import json
from pathlib import Path

BRANCHES = ('reference', 'split', 'menu', 'repeat')
FRAMES = (1, 125, 260, 280)


def require(ok, message):
    """Fail on missing evidence or an invalid control."""
    if not ok:
        raise ValueError(message)


def digest(value):
    """Commit to the exact ordered content of structured observations."""
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def collect(call, owner, folder, binary, hold, now, mode):
    """Select Cube twice or leave the controller neutral for the negative control."""
    from pause_collect import entry, navigate, state, sweep, v, vm
    from census import verify
    entry(call, owner, folder, binary)
    rows = []
    frame = 0
    for index, target in enumerate(FRAMES):
        scene = target >= 260 and mode != 'menu'
        phase = 'boot' if target == 1 else ('scene' if scene else 'menu')
        if target == 260 and mode == 'split':
            for _ in range(2):
                for after in (0, 30):
                    result = call('tap', dict(buttons=['cross'], press_frames=2, after_frames=after))
                    frame += 2 + after
                    require(result['tapped'] == ['cross'] and result['state'] == 'frozen'
                            and state(call('status', {}), owner) == (frame, 'frozen'), 'split press')
        command = 'scene' if target == 260 and mode in ('reference', 'repeat') else 'menu'
        navigate(call, owner, command, frame, target)
        frame = target
        facts = sweep(call, owner, folder, phase, index, frame, verify)
        label = f'{phase}-{index}'
        data = v.read(folder / (label+'.json'))
        with (folder / (label+'.bin')).open('rb') as stream:
            snap = vm.review(data, owner, stream, scene=scene)
        status = data['first']
        require(facts['metadataPages'] == 2**20 and facts['videoBytes'] == 4096*facts['videoPages']
                and facts['videoPages'] == facts['pages']['videoReadableNotRead']
                and snap['mapped_bytes'] == facts['plannedBytes'] > 0, 'coverage')
        rows.append(dict(frame=frame, ticks=status['guest_time']['ticks80MHz'], ppu=digest(snap['ppu']),
                         flags=digest(status['vm_flags4k']), backing=digest(status['vm_backing4k']),
                         pages=digest(snap['pages']), ram=data['sha256'], video=facts['videoSha256'],
                         vmBytes=snap['mapped_bytes'], videoBytes=facts['videoBytes']))
        print(mode, frame, digest(rows[-1]), flush=True)
    v.write(folder/'summary.json', rows)


def compare(branches):
    """Report every changed component without hiding host-induced nondeterminism."""
    require(set(branches) == set(BRANCHES), 'missing branches')
    keys = {'frame','ticks','ppu','flags','backing','pages','ram','video','vmBytes','videoBytes'}
    for rows in branches.values():
        require(tuple(row['frame'] for row in rows) == FRAMES and all(set(row)==keys for row in rows),
                'invalid observations')
    ref = branches['reference']
    return {name: {str(a['frame']): sorted(key for key in a if a[key] != b[key])
                   for a,b in zip(ref, rows, strict=True)} for name,rows in branches.items() if name != 'reference'}


def run(base, generation, build, binary, display):
    """Use a fresh private MCP and machine profile for every branch in the same R7 kit."""
    observations = {}
    launches, pids = set(), set()
    for mode in BRANCHES:
        folder = base/mode
        folder.mkdir(mode=0o700)
        generation(folder,mode,build,binary,display,None)
        info = json.loads((folder/'runtime.json').read_bytes())
        require(info['stopped'] and info['launchId'] not in launches and info['pid'] not in pids,
                'reused guest')
        launches.add(info['launchId'])
        pids.add(info['pid'])
        observations[mode] = json.loads((folder/'summary.json').read_bytes())
    diff = compare(observations)
    report = dict(qualification=False, build=build, binary=binary, launches=len(launches),
                  observations=observations, differences=diff)
    Path('/result/report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(diff), flush=True)
    require(not any(diff['repeat'].values()) and not any(diff['split'].values()), 'replay diverged')
    require(not diff['menu']['1'] and not diff['menu']['125']
            and all({'ram','video'} <= set(diff['menu'][f]) for f in ('260','280')), 'negative control')
