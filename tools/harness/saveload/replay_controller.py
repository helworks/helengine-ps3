"""Transactional R7 save/load for sessions consisting entirely of logged step and tap commands."""
from contextlib import ExitStack
from time import monotonic

from replay_record import canonical, decode, encode, hash_bytes, require
from replay_guest import machine


class Controller:
    """Retain the current RPCS3 while another isolated guest replays a validated checkpoint."""

    def __init__(self, runtime, root, build, binary, display):
        """Acquire the first pre-instruction generation using a fresh profile."""
        self.base = root
        self.launch = lambda path: machine(runtime,path,build,binary,display)
        self.generations = set()
        self.pids = set()
        self.attempts = 0
        with ExitStack() as pending:
            self.active = self._new(pending)
            self.resources = pending.pop_all()

    def _new(self, pending):
        """Reject a generation reused after an unsuccessful replay or previous stop."""
        self.attempts += 1
        candidate = pending.enter_context(self.launch(self.base/f'guest-{self.attempts}'))
        lid, pid, _ = candidate.owner
        require(lid not in self.generations and pid not in self.pids, 'generation reuse')
        self.generations.add(lid)
        self.pids.add(pid)
        return candidate

    def close(self):
        """Require the last producer to acknowledge teardown."""
        self.resources.close()

    def save(self, phase):
        """Return immutable record bytes and a separate hash after a second unchanged read."""
        guest = self.active
        before = guest.sample(phase)
        data = encode(guest.identity, guest.route, before)
        receipt = hash_bytes(data)
        decode(data,receipt,guest.identity)
        require(guest.sample(phase) == before, 'save changed the frozen machine')
        return data, receipt, before

    def load(self, data, receipt):
        """Only expose the replacement once the old guest and all replay evidence are verified."""
        prior = self.active
        route, expected = decode(data,receipt,prior.identity)
        prior.frozen()
        with ExitStack() as pending:
            candidate = self._new(pending)
            require(prior.identity == candidate.identity, 'different private profile')
            for command in route:
                candidate.move(command)
            actual = candidate.sample(expected['phase'])
            require(actual == expected, 'restored state mismatch')
            prior.frozen()
            self.resources.close()
            self.resources = pending.pop_all()
            self.active = candidate
        return actual


def check_rejections(control, data, receipt, expected):
    """Check corrupt bytes, different content and a valid file with a wrong prediction."""
    import json
    changed = json.loads(data)
    changed['identity']['contentSha256'] = '0'*64
    foreign = canonical(changed)
    wrong = json.loads(data)
    wrong['state']['ram'] = '0'*64
    mismatch = canonical(wrong)
    original = control.active
    for raw, pin, reason in ((data[:-1],receipt,'checksum'),
                             (foreign,hash_bytes(foreign),'content binding'),
                             (mismatch,hash_bytes(mismatch),'restored state mismatch')):
        before = control.attempts
        try:
            control.load(raw,pin)
        except ValueError as error:
            require(str(error)==reason and control.active is original
                    and control.attempts==before+int(reason=='restored state mismatch'), 'wrong rejection')
        else:
            raise ValueError('accepted bad checkpoint')
        original.frozen()
    require(original.sample('scene') == expected, 'failed load disturbed active guest')


def run(runtime, root, build, binary, display):
    """Validate three on-disk checkpoints, continuation and repeated restoration on the real guest."""
    from pathlib import Path
    control = Controller(runtime,root,build,binary,display)
    reports = []
    try:
        guest = control.active
        checkpoints = {}
        for phase, target in [('boot',1), ('menu',125), ('scene',260)]:
            if phase == 'scene':
                for _ in range(2):
                    guest.move(['tap',['cross'],4,30])
            guest.move(['step',target-guest.frame])
            data, receipt, saved = control.save(phase)
            path = root/(phase+'.checkpoint')
            with path.open('xb') as stream:
                stream.write(data)
            guest.move(['step',10])
            future = guest.sample(phase)
            require(future['frame']==target+10 and future['ram']!=saved['ram']
                    and future['ticks']>saved['ticks'], 'no progress')
            checkpoints[phase] = path,receipt,saved,future
            print('saved',phase,target,len(data),receipt,flush=True)
        check_rejections(control,path.read_bytes(),receipt,future)
        for phase in ('scene','boot','menu','scene'):
            path,receipt,saved,future = checkpoints[phase]
            start = monotonic()
            require(control.load(path.read_bytes(),receipt)==saved, 'wrong restore')
            elapsed = monotonic()-start
            control.active.move(['step',10])
            require(control.active.sample(phase)==future, 'different continuation')
            reports.append(dict(phase=phase,receipt=receipt,saved=saved,continued=future,
                                loadSeconds=round(elapsed,4)))
            print('verified',phase,round(elapsed,3),flush=True)
    finally:
        control.close()
    require(control.attempts==6, 'unexpected number of boots')
    report = dict(qualification=False,mode='input-replay',build=build,binary=binary,
                  generations=control.attempts,rejections=3,restores=reports,stopped=True)
    Path('/result/report.json').write_bytes(canonical(report))
