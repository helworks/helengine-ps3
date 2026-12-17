"""Portable, content-bound input movies for the two offline PS3 development slots."""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re

from . import dev_cache
from .input_route import Move, require

FORMAT = 'helworks-ps3-input/1'
MAX_BYTES = 8 * 1024 * 1024
MAX_FRAMES = 36000


def canonical(value):
    """Encode the envelope and evidence identically across operating systems."""
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def digest(value):
    """Fingerprint observations without persisting memory, registers or image contents."""
    return hashlib.sha256(canonical(value)).hexdigest()


def identity(variant, decoder):
    """Require the pinned builds and runtime, including the interpreter choice."""
    require(variant in ('A', 'B') and decoder in ('interpreter', 'llvm'), 'bad movie identity')
    return dict(variant=variant, decoder=decoder, image=dev_cache.IMAGE,
                archive=dev_cache.ARCHIVE, content=dev_cache.CONTENT,
                executable=dev_cache.FILES['00' if variant == 'A' else '01'])


def encode(debug, decoder):
    """Export the prefix through this stop and bind even a partial final press."""
    require(debug.valid and 1 <= debug.frame <= MAX_FRAMES, 'invalid movie length')
    edges = []
    end = 0
    for move, expected in debug.route.interval(0, debug.frame):
        end += move.count
        if end == debug.frame:
            expected = debug.latest
            move = Move(move.count, move.chord, move.hold, expected.get('phase', ''), move.set_tick)
        spec = asdict(move)
        if move.set_tick is None:
            del spec['set_tick']
        edges.append(dict(move=spec, evidence=digest(expected) if expected is not None else None))
    require(end == debug.frame, 'incomplete route')
    data = dict(format=FORMAT, identity=identity(debug.route.variant, decoder), edges=edges, end=end)
    encoded = canonical(dict(data=data, sha256=digest(data)))
    require(len(encoded) <= MAX_BYTES, 'movie too large')
    return encoded


def decode(raw, decoder):
    """Reject malformed, truncated and mismatched inputs before stopping the live player."""
    require(0 < len(raw) <= MAX_BYTES, 'invalid movie size')
    try:
        doc = json.loads(raw)
        data = doc['data']
        require(raw == canonical(doc) and set(doc) == {'data', 'sha256'} and doc['sha256'] == digest(data),
                'changed movie')
        variant = data['identity']['variant']
        require(data['format'] == FORMAT and data['identity'] == identity(variant, decoder)
                and set(data) == {'format','identity','edges','end'}, 'wrong runtime or content')
        require(type(data['end']) is int and 1 <= data['end'] <= MAX_FRAMES
                and type(data['edges']) is list and 1 <= len(data['edges']) <= data['end'],
                'bad movie duration')
        edges = []
        for item in data['edges']:
            spec, proof = item['move'], item['evidence']
            require(set(item) == {'move','evidence'} and set(spec)-{'set_tick'} == {'count','hold','phase','chord'}
                    and type(spec['chord']) is list, 'bad segment')
            move = Move(spec['count'], tuple(spec['chord']), spec['hold'], spec['phase'], spec.get('set_tick'))
            require(proof is None or re.fullmatch('[0-9a-f]{64}', proof), 'bad evidence')
            edges.append((move, proof))
        require(edges[0][0] == Move(1) and edges[0][1] and edges[-1][1]
                and sum(m.count for m, _ in edges) == data['end'], 'missing first or final observation')
        return variant, edges
    except (KeyError, TypeError, RecursionError) as error:
        raise ValueError('malformed input movie') from error


def play(debug, raw, decoder):
    """Reconstruct a fresh guest and reject any divergence at recorded command ends."""
    variant, edges = decode(raw, decoder)
    for index, (move, proof) in enumerate(edges):
        observed = debug.start(variant) if index == 0 else debug.move(move)
        if proof is not None and digest(observed) != proof:
            debug.valid = False
            raise ValueError(f'movie diverged at F{debug.frame}')
    return debug.latest


def path(name):
    """Restrict short movie names to the caller's dedicated Sweet Storage directory."""
    require(re.fullmatch('[a-zA-Z0-9_-]{1,48}', name), 'invalid movie name')
    root = Path(os.environ.get('HELWORKS_SWEET_TEMP', ''))
    require(root.parent == Path('C:/sweet-temp') and root.is_dir()
            and root.resolve(strict=True) == root, 'private Sweet Storage path required')
    target = root / ('ps3-' + name + '.json')
    require(target.resolve() == target and (not target.exists()
            or target.is_file() and target.stat().st_nlink == 1), 'redirected movie')
    return target
