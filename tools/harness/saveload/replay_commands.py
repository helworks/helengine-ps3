"""Run a bounded user-selected PS3 R7 debug route with named checkpoints and branches."""
import json
import os
from pathlib import Path
import re

from replay_record import LIMIT, canonical, count, hash_bytes, require

PHASES = ('boot','menu','scene')


def movement(words):
    """Use exactly the same controller and duration restrictions as checkpoint playback."""
    if len(words)==2 and words[0]=='step':
        cmd = ['step',int(words[1])]
    elif len(words)==4 and words[0]=='tap':
        cmd = ['tap',words[1].split('+'),int(words[2]),int(words[3])]
    else:
        raise ValueError('expected step COUNT or tap CHORD PRESS RELEASED')
    count(cmd)
    return cmd


def parse(line):
    """Reject malformed or unsafe requests before packaging or invoking an emulator."""
    require(type(line) is str and 0 < len(line) <= 140, 'invalid command length')
    words = line.split()
    require(bool(words),'empty command')
    verb = words[0]
    if verb in ('step','tap'):
        return movement(words)
    if verb=='sample' and len(words)==2 and words[1] in PHASES:
        return words
    require(len(words)>=2 and re.fullmatch('[A-Za-z0-9_-]{1,32}',words[1]), 'invalid name')
    if verb in ('save','record','persist') and len(words)==3 and words[2] in PHASES:
        return words
    if verb=='load' and len(words)==2:
        return words
    if verb=='seek' and len(words)==3 and 1 <= int(words[2]) <= 5000:
        return [verb,words[1],int(words[2])]
    if verb=='append' and len(words)>=5 and words[2] in PHASES:
        return [*words[:3],movement(words[3:])]
    raise ValueError('unsupported command')


def persist(folder, data, receipt):
    """Preserve only a validated input log and its state hashes, never guest memory."""
    require(len(data) <= LIMIT and receipt == hash_bytes(data), 'checkpoint hash')
    destination = folder/(receipt+'.checkpoint')
    if not destination.exists():
        with destination.open('xb') as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
    with destination.open('rb') as file:
        require(file.read(LIMIT+1) == data, 'checkpoint readback')
    print('persisted',receipt,len(data),flush=True)


def execute(control, lines, folder=None):
    """Only persist hashes, input coordinates and the terminal result of each operation."""
    from replay_timeline import Timeline
    require(type(lines) is list and 1 <= len(lines) <= 48, 'expected 1..48 commands')
    parsed = [parse(line) for line in lines]
    states, branches, results = {}, {}, []
    for line, cmd in zip(lines,parsed,strict=True):
        verb = cmd[0]
        guest = control.active
        result = {}
        if verb in ('step','tap'):
            guest.move(cmd)
        elif verb=='sample':
            result['state'] = guest.sample(cmd[1])
        elif verb in ('save','persist'):
            require(cmd[1] not in states,'duplicate checkpoint')
            data, receipt, result['state'] = control.save(cmd[2])
            states[cmd[1]] = (data,receipt)
            result['receipt'] = receipt
            if verb=='persist':
                persist(folder,data,receipt)
        elif verb=='load':
            require(cmd[1] in states,'unknown checkpoint')
            result['state'] = control.load(*states[cmd[1]])
        elif verb=='record':
            require(cmd[1] not in branches,'duplicate timeline')
            branches[cmd[1]] = Timeline(control,cmd[2])
        else:
            require(cmd[1] in branches,'unknown timeline')
            timeline = branches[cmd[1]]
            if verb=='append':
                result['state'] = timeline.advance(cmd[3],cmd[2])
            else:
                result['seek'] = timeline.seek(cmd[2])
        row = dict(command=line,frame=control.active.frame,**result)
        results.append(row)
        print('debug',line,control.active.frame,hash_bytes(canonical(result)),flush=True)
    return results


def run(runtime, root, build, binary, display):
    """Consume the literal command list from the sealed, read-only experiment kit."""
    from replay_controller import Controller
    lines = json.loads(Path('/audit/commands.json').read_bytes())
    incoming = os.environ.get('HELWORKS_CHECKPOINT')
    if incoming:
        with Path('/checkpoint').open('rb') as file:
            data = file.read(LIMIT+1)
        require(len(data) <= LIMIT and hash_bytes(data)==incoming, 'checkpoint digest')
    control = Controller(runtime,root,build,binary,display)
    try:
        if incoming:
            restored = control.load(data,incoming)
            print('reopened',incoming,restored['frame'],flush=True)
        results = execute(control,lines,Path('/result'))
    finally:
        control.close()
    report = dict(qualification=False,mode='debug',build=build,binary=binary,
                  generations=control.attempts,stopped=True,results=results)
    if incoming:
        report.update(reopened=incoming,restored=restored)
    Path('/result/report.json').write_bytes(canonical(report))
    print('report',hash_bytes(canonical(report)),flush=True)
