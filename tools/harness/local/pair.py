"""Keep the two PS3 Code players paused side by side for fast A/B inspection."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import sys
from time import perf_counter

from .monitor import Debugger, dev_cache, execute, gamepad, require, session


def check_pair(players):
    """Verify both bound HUDs, the exact clock, the input history and independent images."""
    left, right = players
    a,b = left.latest,right.latest
    require(left.valid and right.valid and left.frame == right.frame
            and left.client.launch_id != right.client.launch_id, 'lost independent players')
    require((left.route.variant,right.route.variant)==('A','B')
            and (a['gain'],b['gain']) == (3,5), 'wrong builds')
    require(all(a[k]==b[k] for k in ('tick','elapsedRaw','scenario','tickAddress'))
            and a['png'] != b['png'], 'different progression or missing visual distinction')
    for result in (a,b):
        require(result['result']==(result['tick']*result['gain']+1)&0xffffffff, 'wrong result')
    return dict(frame=left.frame, tick=a['tick'], results=[a['result'],b['result']],
                images=[a['png'],b['png']])


def dispatch(debug, line):
    """Run one command on a dedicated MCP connection, returning its title input witness."""
    if line.startswith('start '):
        execute(debug,line)
        execute(debug,'code')
        gamepad.layout(debug.binding,debug.client.read)
    else:
        require(line.split()[0] in ('step','tap','tick','state','trace','mark','goto','back','seek'),
                'expected step, tap, tick, trace, mark, goto, back, seek or state')
        execute(debug,line)
        if debug.latest.get('phase') != 'scene':
            execute(debug,'scene')
    return gamepad.fields(debug,debug.latest)


def send(pool, players, line):
    """Advance both independent runtimes concurrently, aborting on the first mismatch."""
    start = perf_counter()
    jobs = [pool.submit(dispatch,debug, line or 'start '+variant)
            for debug,variant in zip(players,'AB',strict=True)]
    a,b = [job.result() for job in jobs]
    require(a==b, 'different virtual pad state')
    return dict(command=line or 'code', **check_pair(players), buttons=a, seconds=round(perf_counter()-start,5))


def run(commands):
    """Pay the setup and boot cost once, keeping each subsequent edit local to Code."""
    setup = perf_counter()
    with ExitStack() as stack:
        players = []
        for _ in 'AB':
            client = stack.enter_context(session(dev_cache.PAIR,development=True,decoder='interpreter'))
            players.append(Debugger(client))
        with ThreadPoolExecutor(max_workers=2) as pool:
            print(json.dumps(dict(setup=round(perf_counter()-setup,5))),flush=True)
            print(json.dumps(send(pool,players,None)),flush=True)
            for command in commands:
                line = command.strip()
                if line == 'quit':
                    break
                if line:
                    print(json.dumps(send(pool,players,line)),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-c',dest='commands',action='append')
    args = parser.parse_args()
    run(args.commands if args.commands else sys.stdin)
