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
        require(line.split()[0] in ('step','tap','tick','state','trace','mark','goto','back','seek','until'),
                'expected step, tap, tick, trace, mark, goto, back, seek, until or state')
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


class Fork:
    """Keep two live paused continuations of the same build. No memory snapshot is implied."""

    def __init__(self, players, variant):
        """Mirror one linked build in two independent generations before the split."""
        self.players = players
        self.variant = variant
        self.active = None
        self.owners = None
        self.pads = [None, None]

    def verify(self, index):
        """Require an unchanged paused guest before exposing the parked branch again."""
        player = self.players[index]
        require(player.valid and player.client.launch_id == self.owners[index]
                and player.route.variant == self.variant, 'lost branch identity')
        require(player._observe('scene') == player.latest, 'guest changed while parked')
        require(gamepad.fields(player, player.latest) == self.pads[index], 'pad changed while parked')

    def send(self, pool, line):
        """Mirror commands until fork, then keep each branch independent."""
        start = perf_counter()
        if line == 'fork':
            require(self.active is None and self.owners, 'already forked or not initialized')
            for index in range(2):
                self.verify(index)
            self.active = 0
        elif line in ('use 1', 'use 2'):
            require(self.active is not None, 'fork before switching')
            index = int(line[-1])-1
            self.verify(index)
            self.active = index
        else:
            require(not line or line.split()[0] in ('step','tap','tick','trace','until','state'),
                    'expected step, tap, tick, trace, until, state, fork or use 1|2')
            if self.active is None:
                jobs = [pool.submit(dispatch,p,line or 'start '+self.variant) for p in self.players]
                self.pads = [job.result() for job in jobs]
                a,b = self.players
                ids = tuple(p.client.launch_id for p in self.players)
                require(all(ids) and ids[0] != ids[1] and self.owners in (None, ids),
                        'lost independent generations')
                self.owners = ids
                require(a.frame == b.frame and a.latest == b.latest and self.pads[0] == self.pads[1],
                        'divergence before fork')
            else:
                i = self.active
                self.pads[i] = dispatch(self.players[i], line)
        rows = [dict(frame=p.frame, tick=p.latest['tick'], result=p.latest['result'],
                     png=p.latest['png'], registers=p.latest['registers'], buttons=self.pads[i])
                for i,p in enumerate(self.players)]
        return dict(command=line or 'code', active=None if self.active is None else self.active+1,
                    branches=rows, seconds=round(perf_counter()-start,5))


def run(commands, fork=None):
    """Pay the setup and boot cost once, keeping each subsequent edit local to Code."""
    setup = perf_counter()
    with ExitStack() as stack:
        # Independent stacks ensure a partial startup still closes the other runtime.
        contexts = [stack.enter_context(ExitStack()) for _ in range(2)]
        def open_player(context):
            """Prepare one isolated interpreter without sharing a writable cache."""
            client = context.enter_context(session(dev_cache.PAIR,development=True,decoder='interpreter'))
            return Debugger(client)

        with ThreadPoolExecutor(max_workers=2) as pool:
            players = list(pool.map(open_player,contexts))
            print(json.dumps(dict(setup=round(perf_counter()-setup,5))),flush=True)
            branches = Fork(players, fork) if fork else None
            def submit(line):
                """Send to the mirrored branch or to the two independently linked variants."""
                return branches.send(pool,line) if branches else send(pool,players,line)
            print(json.dumps(submit(None)),flush=True)
            for command in commands:
                line = command.strip()
                if line == 'quit':
                    break
                if line:
                    print(json.dumps(submit(line)),flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-c',dest='commands',action='append')
    parser.add_argument('--fork',choices=('A','B'),help='mirror one build until fork, then use 1 or use 2')
    args = parser.parse_args()
    run(args.commands if args.commands else sys.stdin, args.fork)
