"""Inspect the PS3 Demo Disc's C# HarnessState through verified PPC64 accessors."""
import struct

from .input_route import BUTTONS, Move, require

# InputGamepadButton.cs indices in the engine. The adapter exposes no Home button.
BITS = dict(zip(BUTTONS, (0,1,2,3,4,5,8,9,15,14,6,7,10,13,11,12), strict=True))


def layout(binding, read):
    """Check every accessor's load instruction in the ELF and frozen guest."""
    for name, load in (('Tick','81290008'), ('Held','e9290010'), ('Seen','e9290018'),
                       ('Released','e9290020'), ('Digest','81290028')):
        accessor = 'get_' + name
        pc, code, _, _ = binding.elf.function(f'_ZN12HarnessState{len(accessor)}{accessor}Ev')
        require(code[16:24] == bytes.fromhex('e93f0070' + load) and read('vm',pc,len(code)) == code,
                'wrong HarnessState accessor ' + name)


def fields(debug, sample=None):
    """Read Tick, three uint64 button masks and the uint32 diagnostic digest together."""
    if sample is None:
        sample = debug.binding.sample(debug.client.read, 'scene')
    require(sample['phase'] == 'scene', 'not in Code')
    raw = debug.guest.block(sample['state']+8, 36)
    tick, held, seen, released, checksum = struct.unpack('>I4xQQQI', raw)
    require(tick == sample['tick'] and held & ~seen == released & ~seen == 0, 'inconsistent masks')
    return dict(tick=tick, held=held, seen=seen, released=released, digest=checksum)


def predict(previous, chord, frames):
    """Model HarnessState.Advance independently with unsigned rollover on each multiply."""
    held = sum(1 << BITS[key] for key in chord)
    tick, checksum = previous['tick'], previous['digest']
    for _ in range(frames):
        tick = (tick + 1) & 0xffffffff
        for value in (held & 0xffffffff, held >> 32, tick):
            checksum = ((checksum ^ value)*16777619) & 0xffffffff
    return dict(tick=tick, held=held, seen=previous['seen'] | held,
                released=previous['released'] | (previous['held'] & ~held), digest=checksum)


def exercise(debug):
    """Check each press and release against the game's own state, including a chord."""
    layout(debug.binding, debug.client.read)
    observed = fields(debug)
    require(observed['held'] == 0, 'expected neutral start')
    history = [observed]
    for chord in [(key,) for key in BUTTONS]+[('right','cross')]:
        for move in (Move(2,chord,2), Move(3)):
            predicted = predict(observed, move.chord, move.count)
            debug.move(move)
            observed = fields(debug)
            require(observed == predicted, f'input disagreement at F{debug.frame} for {chord}')
            history.append(observed)
    require(observed['seen'] == observed['released'] == 0xffff, 'missing game input')
    return history
