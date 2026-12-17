"""Inspect and replay the two verified PS3 Code builds on an isolated RPCS3 connection."""
import hashlib
import json
import operator
import re
from collections import OrderedDict

from . import dev_cache
from .input_route import Move, Route, require
from witness.guest import Guest
from witness.ppu import Binding, verify_pair

SLOTS = {'A': '00', 'B': '01'}
CODE = (Move(124, phase='menu'), Move(34, ('cross',), 4), Move(34, ('cross',), 4, 'scene'))


class Debugger:
    """Maintain a reversible input cursor while the guest is frozen between requests."""

    def __init__(self, client, decoder='interpreter'):
        """Validate both ELFs before associating runtime observations with C# fields."""
        self.client = client
        self.decoder = decoder
        self.bindings = {key: Binding(dev_cache.PAIR / slot) for key, slot in SLOTS.items()}
        self.symbols = verify_pair(self.bindings['A'], self.bindings['B'])
        self.guest = Guest(client.read)
        self.marks = {}
        self.generations = set()
        self.images = OrderedDict()
        self.image_bytes = 0
        self.route = Route('A')
        self.frame = 0
        self.valid = False
        self.latest = None

    def _boot(self, variant):
        """Start at pre-first-instruction, rejecting generation reuse and stale content."""
        require(variant in SLOTS, 'expected A or B')
        self.valid = False
        if self.client.launch_id:
            self.client.stop()
        path = f'/game/{SLOTS[variant]}/{dev_cache.SELF}'
        launch = self.client.call('launch', dict(content_path=path))
        lid = launch['launch_id']
        require(lid and lid not in self.generations, 'reused generation')
        self.generations.add(lid)
        self.binding = self.bindings[variant]
        self.frame = 0
        self.latest = None
        self._status()
        self.valid = True

    def _status(self):
        """Confirm the cursor against the actual halted guest and its stop reason."""
        status = self.client.call('status')
        boundary = 'frame_boundary' if self.frame else 'pre_first_instruction'
        require(status['runtime_instance']['launch_id'] == self.client.launch_id
                and status['guest_time']['mode'] == 'deterministic'
                and status['state'] == 'frozen' and status['frame'] == self.frame
                and status['boundary'] == boundary and status['input_override']['pressed_mask'] == 0,
                'unexpected frame, boundary or pad state')

    def registers(self):
        """Read the selected PPU's control registers and 32 GPRs at this flip."""
        reply = self.client.call('get_state')
        values = reply['state']
        keys = {'cpu.r'+str(i) for i in range(32)} | {'cpu.pc', 'cpu.lr', 'cpu.ctr', 'thread.id'}
        require(reply['execution_state'] == 'frozen' and reply['frame'] == self.frame
                and reply['cpu'] == 'ppu0' and keys <= values.keys()
                and all(type(values[k]) is int for k in keys), 'incomplete PPU state')
        return values

    def _observe(self, phase):
        """Bind the image, CPU digest and optional active C# object to a single flip."""
        self._status()
        cpu = self.registers()
        raw = json.dumps(cpu, sort_keys=True, separators=(',', ':')).encode()
        pixels = self.client.frame(self.frame)
        digest = hashlib.sha256(pixels).hexdigest()
        if digest not in self.images:
            self.images[digest] = pixels
            self.image_bytes += len(pixels)
        self.images.move_to_end(digest)
        while self.image_bytes > 64 * 1024 * 1024:
            self.image_bytes -= len(self.images.popitem(last=False)[1])
        result = dict(pc=cpu['cpu.pc'], registers=hashlib.sha256(raw).hexdigest(),
                      cpu=cpu, png=digest)
        if phase:
            result.update(self.binding.sample(self.client.read, phase))
        require(cpu == self.registers(), 'registers changed during inspection')
        return result

    def trace(self, count):
        """Record CPU, framebuffer and linked C# values for each upcoming Code flip."""
        require(1 <= count <= 5000, 'expected 1..5000 samples')
        self.binding.sample(self.client.read, 'scene')
        begin = self.frame
        for _ in range(count):
            self.move(Move(1, phase='scene'))
        return dict(first=begin+1, last=self.frame, count=count, tick=self.latest['tick'])

    def image(self, frame):
        """Return an internal PNG only while it is retained in the private memory cache."""
        digest = self.route.observation(frame)['png']
        require(digest in self.images, 'frame evicted, replay this range')
        return self.images[digest]

    def differences(self, first, last):
        """Compare two recorded flips without resuming RPCS3 or making a new MCP call."""
        a, b = (self.route.observation(f) for f in (first, last))
        def changes(x, y):
            """Expose new, removed and modified fields, including register values."""
            return {k: [x.get(k), y.get(k)] for k in sorted(x.keys() | y.keys())
                    if k != 'cpu' and x.get(k) != y.get(k)}
        return dict(first=first, last=last, fields=changes(a,b), cpu=changes(a['cpu'], b['cpu']))

    def _advance(self, move):
        """Consume an exact pad segment, checking both its acknowledgement and terminal state."""
        self.valid = False
        if move.set_tick is not None:
            self._edit_tick(move.set_tick)
        if move.hold:
            after = move.count - move.hold
            reply = self.client.call('tap', dict(buttons=list(move.chord), press_frames=move.hold,
                                                 after_frames=after))
            require(sorted(reply['tapped']) == sorted(move.chord) and reply['press_frames'] == move.hold
                    and reply['after_frames'] == after, 'unexpected pad reply')
        else:
            reply = self.client.call('step', dict(count=move.count))
            require(reply['frame_before'] == self.frame and reply['completed'] == move.count
                    and reply['frame'] == self.frame + move.count and reply['unit'] == 'frames'
                    and reply['status'] == 'completed', 'incomplete step')
        require(reply['state'] == 'frozen', 'not paused after movement')
        self.frame += move.count
        if not self.latest:
            self.binding.code(self.client.read)
        self.latest = self._observe(move.phase)
        if move.set_tick is not None:
            require(self.latest['tick'] == (move.set_tick + 1) & 0xffffffff, 'wrong Tick after Update')

    def _edit_tick(self, value):
        """Resolve only the Code receiver's uint32 Tick and verify its frozen big-endian write."""
        self._status()
        self.binding.code(self.client.read)
        sample = self.binding.sample(self.client.read, 'scene')
        address = sample['tickAddress']
        registers = self.registers()
        require(address == sample['state'] + 8 and address % 4 == 0
                and self.guest.block(address, 4).hex() == sample['tickRaw'], 'stale Tick')
        raw = value.to_bytes(4, 'big')
        ack = self.client.call('write_memory', dict(memory_type='vm', address=address, hex=raw.hex()))
        require(ack['execution_state'] == 'frozen' and ack['memory_type'] == 'vm'
                and ack['address'] == address and ack['written'] == ack['input_bytes'] == 4
                and ack['input_kind'] == 'hex' and ack['input_sha256'] == hashlib.sha256(raw).hexdigest()
                and self.guest.block(address, 4) == raw and self.registers() == registers, 'Tick edit failed')
        self._status()

    def move(self, move):
        """Record an edit from the cursor, preserving the future of any named branch."""
        start = self.frame
        self._advance(move)
        self.route = self.route.branch(start, move, self.latest)
        self.valid = True
        return self.latest

    def start(self, variant):
        """Record a verified first flip before accepting input."""
        self._boot(variant)
        self.route = Route(variant)
        return self.move(Move(1))

    def seek(self, route, target, restart=False):
        """Replay validated edges on backward seeks and continue live on forward seeks."""
        require(1 <= target <= route.end, 'destination outside recorded route')
        if restart or route is not self.route or target < self.frame or not self.valid:
            self._boot(route.variant)
        for move, expected in route.interval(self.frame, target):
            self._advance(move)
            if expected is not None:
                changed = [key for key in expected.keys() | self.latest.keys()
                           if expected.get(key) != self.latest.get(key)]
                require(not changed, f'divergence at F{self.frame}: {sorted(changed)}')
        self.route = route
        self.valid = True
        return self.latest

    def mark(self, name):
        """Keep a branch in memory, including independent evidence for an in-between stop."""
        require(re.fullmatch('[A-Za-z0-9_-]{1,40}', name) and name not in self.marks,
                'use a new short bookmark name')
        self.marks[name] = (self.route, self.frame, self.latest)
        return dict(name=name, frame=self.frame, end=self.route.end)

    def restore(self, name):
        """Return to a named branch only if its endpoint reproduces the original evidence."""
        require(name in self.marks, 'unknown bookmark')
        route, frame, evidence = self.marks[name]
        self.seek(route, frame)
        self.valid = False
        self.latest = self._observe(evidence.get('phase', ''))
        self.valid = self.latest == evidence
        require(self.valid, 'bookmark mismatch')
        return self.latest

    def rerun(self, variant):
        """Run the same recorded pad prefix on the other linked build with clock checks."""
        require(variant in SLOTS and variant != self.route.variant, 'select the other build')
        old, target = self.route, self.frame
        require(self.latest.get('phase') == 'scene', 'inspect the Code scene before comparing')
        before = self.latest
        self._boot(variant)
        candidate = Route(variant)
        for move, expected in old.interval(0, target):
            if self.frame + move.count == target:
                move = Move(move.count, move.chord, move.hold, 'scene', move.set_tick)
                expected = before
            self._advance(move)
            now = self.latest
            if expected is not None:
                if move.phase == 'scene':
                    require(all(now[k] == expected[k] for k in ('tick', 'elapsedRaw', 'scenario'))
                            and now['gain'] != expected['gain'], 'changed Code pacing')
                elif move.phase == 'menu' or self.frame == 1:
                    require(now['png'] == expected['png'], 'changed pre-scene image')
            candidate = candidate.branch(candidate.end, move, now)
        require(before['result'] != self.latest['result'] and before['png'] != self.latest['png'],
                'missing visible Code difference')
        self.route = candidate
        self.valid = True
        return dict(before=before, after=self.latest)

    def until(self, field, relation, target, limit):
        """Stop on the first matching flip, including the current paused one."""
        tests = {name: getattr(operator, name) for name in ('eq', 'ne', 'lt', 'le', 'gt', 'ge')}
        require(relation in tests and 1 <= limit <= 5000, 'expected comparison and 1..5000 flips')
        scene = field in ('tick', 'result')
        require(scene or field in {'cpu.pc', 'cpu.lr', 'cpu.ctr'} |
                {f'cpu.r{i}' for i in range(32)}, 'unsupported breakpoint field')
        require(0 <= target < (1 << (32 if scene else 64)), 'unsigned target out of range')
        if scene:
            current = self.binding.sample(self.client.read, 'scene')
        else:
            current = self.registers()
        start = self.frame
        previous = None
        while True:
            value = current[field]
            hit = tests[relation](value, target)
            if hit or self.frame-start == limit:
                return dict(hit=hit, field=field, value=value, previous=previous,
                            frame=self.frame, advanced=self.frame-start)
            previous = value
            sample = self.move(Move(1, phase='scene' if scene else ''))
            current = sample if scene else sample['cpu']

    def watch(self, address, length, limit):
        """Stop at the first flip with changed bytes, including the previous value."""
        require(1 <= length <= 256 and 1 <= limit <= 5000, 'watch 1..256 bytes for 1..5000 frames')
        first = self.guest.block(address, length)
        start = self.frame
        for _ in range(limit):
            self.move(Move(1))
            now = self.guest.block(address, length)
            if first != now:
                break
        return dict(address=address, previous=first.hex(), current=now.hex(), changed=first != now,
                    advanced=self.frame-start)
