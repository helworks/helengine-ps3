"""Opt-in local Demo Disc check for navigation, input splitting, watch, trace and A/B controls."""
from pathlib import Path
import argparse
import hashlib
import json
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from .monitor import Debugger, dev_cache, execute, require, session
from . import movie


def pad(debug):
    """Replay every digital button and a chord on independent Demo Disc launches."""
    execute(debug, 'start A')
    execute(debug, 'code')
    buttons = execute(debug, 'buttons')
    require(len(set(buttons)) == len(buttons) == 16, 'incomplete digital pad')
    for button in (*buttons, 'right+cross'):
        execute(debug, f'tap {button} 2 3')
    before = debug.latest
    raw = movie.encode(debug, debug.decoder)
    require(movie.play(debug, raw, debug.decoder) == before and debug.frame == 278
            and len(debug.generations) == 2, 'pad replay')
    print(json.dumps(dict(check='passed', digital=buttons, frame=debug.frame, launches=2,
                          qualification=False, image=before['png'])), flush=True)


def exercise(debug):
    """Test a recorded branch, a mid-press edit and a matching fresh Code relaunch."""
    def send(line):
        """Print a short result without dumping live register values or image bytes."""
        start = perf_counter()
        result = execute(debug, line)
        print(json.dumps(dict(command=line, frame=debug.frame, variant=debug.route.variant,
                              seconds=round(perf_counter()-start, 6))), flush=True)
        return result

    send('start A')
    first = send('code')
    require(first['tick'] == 32 and first['result'] == 97, 'unexpected Code entry')
    address = first['tickAddress']
    change = send(f'watch {address} 4 2')
    require(change['previous'] == '00000020' and change['current'] == '00000021'
            and change['advanced'] == 1, 'missed tick')
    send('trace 6')
    send('mark main')
    original = debug.latest
    require(original['tick'] == 39 and original['result'] == 118, 'unexpected F200')
    past = send('inspect 195')['observation']
    require(past['tick'] == 34 and debug.frame == 200 and past['png'] ==
            hashlib.sha256(debug.image(195)).hexdigest(), 'wrong historical observation')
    diff = send('diff 195 200')
    require(diff['fields']['tick'] == [34, 39] and diff['fields']['result'] == [103, 118],
            'unexpected trace difference')
    send('seek 127')
    require(send('goto main') == original, 'split input replay')
    revised = send('compare B')['after']
    require(revised['tick'] == 39 and revised['result'] == 196, 'edit failed')
    require(send('goto main') == original, 'rollback mismatch')
    send('back 2')
    send('step 1')
    require(debug.route.end == 199 and debug.marks['main'][0].end == 200, 'lost original future')
    print(json.dumps(dict(check='passed', methods='development replay only', launches=len(debug.generations),
                          tick=original['tick'], results=[original['result'], revised['result']],
                          images=[original['png'], revised['png']])), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pad', action='store_true', help='exercise all 16 digital inputs and a chord')
    options = parser.parse_args()
    with session(dev_cache.PAIR, development=True, decoder='interpreter') as client:
        (pad if options.pad else exercise)(Debugger(client))
