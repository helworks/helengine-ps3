"""Frame-addressed R7 input timeline backed by independently verified replay checkpoints."""
from copy import deepcopy

from replay_record import count, decode, encode, hash_bytes, require


def part(command, left, right):
    """Cut a press at either edge without inserting a phantom released frame."""
    require(0 <= left < right <= count(command), 'bad segment')
    if command[0] == 'step' or left >= command[2]:
        return ['step',right-left]
    pressed = min(right,command[2]) - left
    return ['tap',list(command[1]),pressed,right-left-pressed]


def pads(route):
    """Expand at most 5,000 virtual input frames for prefix comparison."""
    trace = []
    for command in route:
        n = count(command)
        held = command[2] if command[0] == 'tap' else 0
        if held:
            trace.extend([tuple(sorted(command[1]))]*held)
        trace.extend([()]*(n-held))
    return trace


class Timeline:
    """Associate each recorded command end with a full R7 state receipt."""

    def __init__(self, control, phase):
        """Start at an observed post-boot halt, preserving its entire input prefix."""
        self.control = control
        self.start = control.active.frame
        self.identity = dict(control.active.identity)
        self.commands = deepcopy(control.active.route)
        self.end = self.start
        self.points = {}
        self._observe(phase)

    def _observe(self, phase):
        """Keep an endpoint bound to the recorded pad prefix and measured VM layout."""
        guest = self.control.active
        require(guest.identity == self.identity and guest.frame == self.end
                and pads(self.commands) == pads(guest.route), 'unexpected recording cursor')
        state = guest.sample(phase)
        raw = encode(self.identity,self.commands,state)
        pin = hash_bytes(raw)
        decode(raw,pin,self.identity)
        self.points[self.end] = raw,pin
        return state

    def advance(self, command, phase):
        """Extend only at the tip. Fork explicitly before changing earlier inputs."""
        guest = self.control.active
        require(guest.frame == self.end and pads(guest.route) == pads(self.commands), 'not at tip')
        guest.move(command)
        self.commands.append(deepcopy(command))
        self.end = guest.frame
        return self._observe(phase)

    def seek(self, target):
        """Replay to a frame, checking each recorded endpoint crossed on a live continuation."""
        require(type(target) is int and self.start <= target <= self.end, 'target outside recording')
        guest = self.control.active
        require(guest.identity == self.identity, 'different content')
        expected = pads(self.commands)
        reusable = self.start <= guest.frame <= target and pads(guest.route) == expected[:guest.frame]
        if reusable and guest.frame in self.points:
            _, wanted = decode(*self.points[guest.frame], self.identity)
            require(guest.sample(wanted['phase']) == wanted, 'changed start of continuation')
        if not reusable:
            nearest = max(f for f in self.points if f <= target)
            self.control.load(*self.points[nearest])
            guest = self.control.active
        offset = 0
        for command in self.commands:
            stop = offset + count(command)
            if offset >= target:
                break
            if stop > guest.frame:
                guest.move(part(command, max(0,guest.frame-offset), min(target,stop)-offset))
                if guest.frame in self.points:
                    _, wanted = decode(*self.points[guest.frame], self.identity)
                    require(guest.sample(wanted['phase']) == wanted, 'timeline diverged')
            offset = stop
        guest.frozen()
        require(guest.frame == target and pads(guest.route) == expected[:target], 'target not reached')
        return dict(frame=target, recorded=target in self.points, reused=reusable)


def run(runtime, root, build, binary, display):
    """Replay across menu input boundaries and prove that a new branch preserves its parent."""
    from pathlib import Path
    from time import monotonic
    from replay_controller import Controller
    from replay_record import canonical
    control = Controller(runtime,root,build,binary,display)
    visits = []
    try:
        control.active.move(['step',1])
        original = Timeline(control,'boot')
        original.advance(['step',124],'menu')
        original.advance(['tap',['cross'],4,30],'menu')
        scene = original.advance(['tap',['cross'],4,97],'scene')
        tip = original.advance(['step',20],'scene')

        def visit(path, frame):
            """Measure the complete verified seek including any necessary new launch."""
            start = monotonic()
            row = path.seek(frame)
            row.update(seconds=round(monotonic()-start,4),branch='main' if path is original else 'alternate')
            print(row,flush=True)
            visits.append(row)

        visit(original,127)
        visit(original,260)
        visit(original,260)
        visit(original,280)
        visit(original,125)
        fork = Timeline(control,'menu')
        other = fork.advance(['step',135],'menu')
        require(other['ram'] != scene['ram'] and other['video'] != scene['video'], 'missing branch effect')
        visit(original,260)
        visit(fork,260)
        visit(original,280)
        require(control.active.sample('scene') == tip, 'lost parent branch')
        control.active.move(['step',1])
        later = control.active.sample('scene')
        require(later['frame']==281 and later['ticks']>tip['ticks'] and later['ram']!=tip['ram'], 'no progress')
    finally:
        control.close()
    report = dict(qualification=False,mode='timeline-replay',build=build,binary=binary,
                  generations=control.attempts,stopped=True,visits=visits,scene=scene,
                  alternate=other,tip=tip,continued=later)
    Path('/result/report.json').write_bytes(canonical(report))
