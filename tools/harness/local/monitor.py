"""Interactive PS3 development console. Run from the root with python -m tools.harness.local.monitor."""
import argparse
import base64
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from .debugger import CODE, Debugger, Move, require
from .launch import dev_cache, session
from . import gamepad, movie
from .input_route import BUTTONS

HELP = [
    'code | start A|B | state | scene | menu | regs | symbols',
    'step N | buttons | pad | tap cross+right HOLD RELEASED | read ADDRESS BYTES | watch ADDRESS BYTES LIMIT',
    'trace N | inspect FRAME | diff FIRST LAST | png FRAME (base64)',
    'until tick|result|cpu.pc|cpu.r0..cpu.r31 eq|ne|lt|le|gt|ge VALUE LIMIT (frame boundaries)',
    'tick UINT32 (edit Code and advance one frame)',
    'export NAME | play NAME (input movies in HELWORKS_SWEET_TEMP)',
    'mark NAME | marks | goto NAME | back N | seek FRAME | replay | compare A|B | quit',
]


def execute(debug, line):
    """Parse a single command without evaluating shell expressions or accepting file paths."""
    words = line.split()
    if words == ['help']:
        return HELP
    if words == ['buttons']:
        return BUTTONS
    if len(words) == 2 and words[0] == 'start':
        return debug.start(words[1])
    require(debug.valid, 'invalidated cursor, restart with start A or start B')
    if words == ['state']:
        return debug.latest
    if words == ['regs']:
        return debug.registers()
    if words == ['pad']:
        gamepad.layout(debug.binding, debug.client.read)
        return gamepad.fields(debug)
    if words == ['symbols']:
        return debug.binding.describe()
    if words in (['menu'], ['scene']):
        sample = debug.binding.sample(debug.client.read, words[0])
        debug.latest = {key: debug.latest[key] for key in ('pc', 'cpu', 'registers', 'png')} | sample
        return sample
    if len(words) == 5 and words[0] == 'until':
        return debug.until(words[1], words[2], int(words[3], 0), int(words[4]))
    if words == ['code']:
        require(debug.frame == 1, 'code requires F1, restart with start A or start B')
        for move in CODE:
            debug.move(move)
        return debug.latest
    if words == ['marks']:
        return {name: dict(variant=route.variant, frame=frame, end=route.end)
                for name, (route, frame, _) in debug.marks.items()}
    if words == ['replay']:
        return debug.seek(debug.route, debug.frame, restart=True)
    if len(words) == 2:
        action, arg = words
        if action == 'tick':
            return debug.move(Move(1, phase='scene', set_tick=int(arg, 0)))
        if action == 'export':
            target = movie.path(arg)
            data = movie.encode(debug, debug.decoder)
            with target.open('xb') as output:
                output.write(data)
            return dict(name=target.name, size=len(data))
        if action == 'play':
            with movie.path(arg).open('rb') as source:
                return movie.play(debug, source.read(movie.MAX_BYTES+1), debug.decoder)
        if action == 'trace':
            return debug.trace(int(arg))
        if action == 'inspect':
            return dict(recorded=int(arg), observation=debug.route.observation(int(arg)))
        if action == 'png':
            return dict(recorded=int(arg), pngBase64=base64.b64encode(debug.image(int(arg))).decode())
        if action == 'step':
            return debug.move(Move(int(arg)))
        if action == 'mark':
            return debug.mark(arg)
        if action == 'goto':
            return debug.restore(arg)
        if action == 'compare':
            return debug.rerun(arg)
        if action == 'back':
            require(int(arg) > 0, 'expected positive distance')
            return debug.seek(debug.route, debug.frame-int(arg))
        if action == 'seek':
            return debug.seek(debug.route, int(arg))
    if len(words) == 3 and words[0] == 'diff':
        return debug.differences(int(words[1]), int(words[2]))
    if len(words) == 4 and words[0] == 'tap':
        hold, released = map(int, words[2:])
        return debug.move(Move(hold+released, tuple(words[1].split('+')), hold))
    if len(words) == 3 and words[0] == 'read':
        size = int(words[2])
        require(1 <= size <= 256, 'read 1..256 bytes')
        return dict(hex=debug.guest.block(int(words[1], 0), size).hex())
    if len(words) == 4 and words[0] == 'watch':
        return debug.watch(int(words[1], 0), int(words[2]), int(words[3]))
    raise ValueError('unknown command or wrong arguments, see help')


def run(debug, commands, variant):
    """Expose one JSON observation per command and stop batch jobs on the first error."""
    def send(line):
        """Report guest coordinates only after successful execution."""
        start = perf_counter()
        result = execute(debug, line)
        print(json.dumps(dict(command=line, variant=debug.route.variant, frame=debug.frame,
                              end=debug.route.end, elapsed=round(perf_counter()-start, 4),
                              result=result), sort_keys=True), flush=True)

    send('start ' + variant)
    if commands:
        for line in commands:
            if line.strip() == 'quit':
                break
            send(line)
        return
    for line in sys.stdin:
        if line.strip() == 'quit':
            break
        if line.strip():
            try:
                send(line.strip())
            except ValueError as error:
                print(json.dumps(dict(error=str(error), valid=debug.valid)), flush=True)


def main():
    """Start a private local runtime using only the two attested development slots."""
    parser = argparse.ArgumentParser(description=__doc__, epilog=' / '.join(HELP))
    parser.add_argument('--variant', choices=('A', 'B'), default='A')
    parser.add_argument('--decoder', choices=('llvm', 'interpreter'), default='interpreter')
    parser.add_argument('-c', action='append', dest='commands', help='command, repeatable')
    args = parser.parse_args()
    with session(dev_cache.PAIR, development=True, decoder=args.decoder) as client:
        run(Debugger(client, args.decoder), args.commands, args.variant)


if __name__ == '__main__':
    main()
