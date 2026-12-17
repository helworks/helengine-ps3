"""Bounded R7 replay checkpoints with an external file hash and no guest writes."""
from hashlib import sha256
import json
import re

FORMAT = 'helworks-ps3-r7-input-checkpoint/1'
BUTTONS = set('cross circle square triangle l1 r1 l2 r2 select start l3 r3 up right down left'.split())
MAX = 5000
LIMIT = 1024*1024


def require(test, message):
    """Reject a request before touching a machine or allocating another boot."""
    if not test:
        raise ValueError(message)


def canonical(obj):
    """Define deterministic checkpoint bytes, including field names and exact JSON types."""
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(',', ':')).encode('ascii')


def hash_bytes(raw):
    """Hash exactly the bytes handed to the controller."""
    return sha256(raw).hexdigest()


def count(command):
    """Restrict replay to completed frame steps and port-zero digital input segments."""
    require(type(command) is list and command, 'bad command')
    if command[0] == 'step':
        require(len(command) == 2 and type(command[1]) is int and 1 <= command[1] <= MAX, 'step')
        return command[1]
    require(len(command) == 4 and command[0] == 'tap', 'not a pad command')
    _, keys, press, after = command
    require(type(keys) is list and 1 <= len(keys) <= 16 and all(type(k) is str for k in keys)
            and set(keys) <= BUTTONS and len(keys) == len(set(keys)), 'bad chord')
    require(type(press) is type(after) is int and press > 0 and after >= 0 and press+after <= MAX,
            'bad duration')
    return press+after


def encode(identity, route, observation):
    """Serialize only the input route, trusted profile binding and observed endpoint."""
    return canonical(dict(format=FORMAT, identity=identity, commands=route, state=observation))


def decode(raw, expected, identity):
    """Validate external receipt, runtime, coverage, route and endpoint before loading."""
    require(type(raw) is bytes and 0 < len(raw) <= LIMIT and hash_bytes(raw) == expected, 'checksum')
    try:
        obj = json.loads(raw)
        require(canonical(obj) == raw and set(obj) == {'format','identity','commands','state'}
                and obj['format'] == FORMAT and obj['identity'] == identity, 'content binding')
        route, sample = obj['commands'], obj['state']
        require(type(route) is list and 1 <= len(route) <= MAX, 'empty route')
        total = sum(count(cmd) for cmd in route)
        require(0 < total <= MAX and type(sample['frame']) is int and total == sample['frame'], 'frame')
        hashes = {'ppu','layout','ram','video'}
        require(set(sample) == hashes | {'frame','phase','ticks','vmBytes','videoBytes'}
                and sample['phase'] in ('boot','menu','scene')
                and type(sample['ticks']) is int and sample['ticks'] > 0
                and type(sample['vmBytes']) is int and 0 < sample['vmBytes'] <= 2**32
                and sample['vmBytes']%4096 == 0 and type(sample['videoBytes']) is int
                and sample['videoBytes'] == 59904*4096
                and all(re.fullmatch('[a-f0-9]{64}', sample[k]) for k in hashes), 'state descriptor')
        return route,sample
    except (KeyError, TypeError, RecursionError) as error:
        raise ValueError('invalid checkpoint') from error
