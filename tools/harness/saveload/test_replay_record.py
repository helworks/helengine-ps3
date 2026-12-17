"""Offline transaction and malformed checkpoint tests with no running guest."""
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
import os
from tempfile import TemporaryDirectory
import unittest

from replay_controller import Controller
from replay_timeline import Timeline, pads
from replay_commands import execute
from replay_record import canonical, count, decode, encode, hash_bytes
import launch_replay
from review_replay import review
import check_reopen


class Fake:
    """Emulate one fresh generation with deterministic digest values for control-flow tests."""

    def __init__(self, serial):
        """Keep each machine identity distinct even when its content is identical."""
        self.identity = dict(content='dummy', binary='dummy')
        self.owner = 'launch-'+str(serial),serial,'build'
        self.frame = 0
        self.route = []
        self.stopped = False

    def frozen(self):
        """Reject use after the instance is closed."""
        if self.stopped:
            raise ValueError('dead machine')

    def move(self, cmd):
        """Count the input segment as an independent frozen advancement."""
        self.frozen()
        self.frame += count(cmd)
        self.route.append(cmd)

    def sample(self, phase):
        """Return a distinct state for each endpoint."""
        self.frozen()
        return dict(phase=phase,frame=self.frame,ticks=self.frame+1,ppu='a'*64,ram=hash_bytes(canonical(pads(self.route))),
                    video='b'*64,layout='c'*64,vmBytes=4096,videoBytes=59904*4096)


class Tests(unittest.TestCase):
    """Verify that bad files never steal control and failed guests are closed."""

    def setUp(self):
        """Install a resource-tracked replacement for the private launcher."""
        self.instances = []

        @contextmanager
        def spawn(path):
            instance = Fake(len(self.instances)+1)
            self.instances.append(instance)
            try:
                yield instance
            finally:
                instance.stopped = True

        ctrl = self.ctrl = Controller.__new__(Controller)
        ctrl.base,ctrl.launch = Path('/virtual'),spawn
        ctrl.generations,ctrl.pids,ctrl.attempts = set(),set(),0
        ctrl.resources = ExitStack()
        self.addCleanup(ctrl.close)
        ctrl.active = ctrl._new(ctrl.resources)
        ctrl.active.move(['step',125])
        ctrl.active.move(['tap',['cross'],4,30])
        self.raw,self.pin,self.expected = ctrl.save('menu')

    def test_persisted(self):
        """The externally pinned record can be read again after advancing."""
        with TemporaryDirectory(dir=os.environ['HELWORKS_SWEET_TEMP']) as path:
            root = Path(path)
            rows = execute(self.ctrl,['persist start menu','persist same menu','step 1'],root)
            self.assertEqual(rows[0]['receipt'],self.pin)
            file = root/(self.pin+'.checkpoint')
            self.assertEqual(self.ctrl.load(file.read_bytes(),self.pin),self.expected)
            file.write_bytes(b'broken')
            with self.assertRaisesRegex(ValueError,'readback'):
                execute(self.ctrl,['persist other menu'],root)
            self.assertEqual(file.read_bytes(),b'broken')

    def test_interpreter_profile(self):
        """The selected decoder must be checked in the live config and isolated from the LLVM recipe."""
        import io
        import tarfile
        base = launch_replay.package(commands=['step 2'])[0]
        pin, data = launch_replay.package(commands=['step 2'],interpreter=True)
        self.assertNotEqual(pin,base)
        with tarfile.open(fileobj=io.BytesIO(data)) as source:
            for name in ('session.py','debug_identity.py'):
                script = source.extractfile(name).read()
                self.assertIn(b'Interpreter (static)',script)
                self.assertNotIn(b'Recompiler (LLVM)',script)
        with self.assertRaises(ValueError):
            launch_replay.package(True,interpreter=True)

    def test_mount(self):
        """Do not accept caller supplied host paths, shell fragments or unbound inputs."""
        args = ['ps3-debug-123456abcdef',self.pin]
        line = ['sample menu']
        for restore in (['../outside',self.pin],[args[0],self.pin+';'],args[:1],['ps3-debug-'+'0'*13,self.pin]):
            with self.assertRaises(ValueError):
                launch_replay.mount_checkpoint('',restore,line)
        with self.assertRaises(ValueError):
            launch_replay.mount_checkpoint('',args,None)
        script = 'verify\nmedia=()\n--mount "type=bind,src=$out,dst=/result"'
        patched = launch_replay.mount_checkpoint(script,args,line)
        self.assertIn('dst=/checkpoint,readonly',patched)
        self.assertIn('HELWORKS_CHECKPOINT='+self.pin,patched)

    def test_continuation_in_new_run(self):
        """A valid initial state cannot conceal a divergent continuation in another process."""
        with TemporaryDirectory(dir=os.environ['HELWORKS_SWEET_TEMP']) as path:
            self.ctrl.active.move(['tap',['cross'],4,30])
            self.ctrl.active.move(['step',67])
            raw, pin, state = self.ctrl.save('scene')
            prefix = ['step 125','tap cross 4 30','tap cross 4 30','step 67']
            future = ['step 10','sample scene']
            base = dict(build=check_reopen.BUILD,binary=check_reopen.BINARY,
                        qualification=False,mode='debug',stopped=True)
            self.ctrl.close()
            self.ctrl.active = self.ctrl._new(self.ctrl.resources)
            rows = execute(self.ctrl,prefix+['persist base scene']+future,Path(path))
            left = canonical(dict(base,generations=1,results=rows))
            self.ctrl.load(raw,pin)
            right = dict(base,generations=2,reopened=pin,restored=state,
                         results=execute(self.ctrl,['sample scene']+future))
            self.assertEqual(check_reopen.verify(left,canonical(right))['record'],pin)
            right['results'][-1]['state']['video'] = 'e'*64
            with self.assertRaisesRegex(ValueError,'continuation mismatch'):
                check_reopen.verify(left,canonical(right))

    def test_twice(self):
        """Repeated loads always launch a distinct machine and match later execution."""
        ctrl = self.ctrl
        ctrl.active.move(['step',5])
        future = ctrl.active.sample('menu')
        for _ in range(2):
            self.assertEqual(ctrl.load(self.raw,self.pin),self.expected)
            self.assertTrue(all(p.stopped for p in self.instances[:-1]))
            self.assertFalse(ctrl.active.stopped)
            ctrl.active.move(['step',5])
            self.assertEqual(ctrl.active.sample('menu'),future)
        self.assertEqual(ctrl.attempts,3)

    def test_refused(self):
        """Reject broken binding, count, type, digest and unrecognized commands before boot."""
        for raw in (self.raw[:-1],b'',b'{}',self.raw+b' '):
            with self.assertRaises(ValueError):
                self.ctrl.load(raw,self.pin)
        for command in (['write',0,1],['step',True],['step',-1],['step',5001],
                        ['tap',['other'],1,0],['tap',['cross','cross'],2,2],['tap',['cross'],0,34]):
            doc = json.loads(self.raw)
            doc['commands'][1] = command
            raw = canonical(doc)
            with self.assertRaises(ValueError):
                self.ctrl.load(raw,hash_bytes(raw))
        with self.assertRaises(ValueError):
            decode(self.raw,self.pin,{'content':'foreign'})
        self.assertEqual(self.ctrl.attempts,1)
        self.assertEqual(self.ctrl.active.sample('menu'),self.expected)

    def test_incorrect_endpoint(self):
        """Even a correctly sealed but inconsistent state cannot replace an active guest."""
        ctrl = self.ctrl
        original = ctrl.active
        wrong = dict(self.expected, video='a'*64)
        raw = encode(original.identity,original.route,wrong)
        with self.assertRaisesRegex(ValueError,'restored state mismatch'):
            ctrl.load(raw,hash_bytes(raw))
        self.assertTrue(self.instances[-1].stopped)
        self.assertIs(ctrl.active,original)
        self.assertEqual(original.sample('menu'),self.expected)

    def test_build(self):
        """Exercise the offline assembly and validate that a repeat produces the same kit."""
        self.assertEqual(launch_replay.package()[0],
                         '15067067a4ca7b557f8a9c9b5aeebe3734f4ca1c6e238610a9d672a348537a33')
        self.assertNotEqual(launch_replay.package(),launch_replay.package(True))

    def test_measured(self):
        """Pin the server result and reject an inconsistent second scene continuation."""
        raw = Path(__file__).with_name('replay-result.json').read_bytes()
        self.assertEqual(hash_bytes(raw),'3a16f8fd534659741ede4265e218e5dec6187438b11a1a6a1d98bd23b8123ad4')
        self.assertEqual(len(review(raw)),4)
        changed = json.loads(raw)
        changed['restores'][3]['continued']['video'] = '0'*64
        with self.assertRaisesRegex(ValueError,'repeat load mismatch'):
            review(canonical(changed))

    def test_timeline(self):
        """Seek through a press, fork to idle frames, then switch freely between both futures."""
        timeline = Timeline(self.ctrl,'menu')
        tip = timeline.advance(['tap',['cross'],4,30],'scene')
        self.assertFalse(timeline.seek(161)['recorded'])
        self.assertTrue(timeline.seek(193)['reused'])
        self.assertEqual(self.ctrl.active.sample('scene'),tip)
        timeline.seek(159)
        alternate = Timeline(self.ctrl,'menu')
        changed = alternate.advance(['step',34],'menu')
        self.assertNotEqual(changed['ram'],tip['ram'])
        self.assertFalse(timeline.seek(193)['reused'])
        self.assertEqual(self.ctrl.active.sample('scene'),tip)
        self.assertFalse(alternate.seek(193)['reused'])
        self.assertEqual(self.ctrl.active.sample('menu'),changed)
        for frame in (158,194,False):
            with self.assertRaises(ValueError):
                timeline.seek(frame)

    def test_timeline_report(self):
        """Verify every jump and the final continuation in the measured R7 report."""
        self.assertEqual(launch_replay.package(True)[0],
                         'b2c4329560e60c562aafdfa2655c4827bb19907adbb32733a7b06179f788af00')
        raw = Path(__file__).with_name('timeline-result.json').read_bytes()
        self.assertEqual(hash_bytes(raw),'c419b3d035165c85fdafa1e6764b8dc0b3b231c53f77d0415a80f2194d9455b7')
        self.assertEqual(len(review(raw)),8)

    def test_custom_commands(self):
        """Persist state and branch independently from a restricted list of literal inputs."""
        lines = ['save first menu','record initial menu','append initial scene tap cross 4 30',
                 'seek initial 161','seek initial 193','load first','sample menu']
        rows = execute(self.ctrl,lines)
        self.assertEqual([r['frame'] for r in rows],[159,159,193,161,193,159,159])
        self.assertEqual(rows[0]['state'],rows[-1]['state'])
        self.assertTrue(launch_replay.package(commands=lines)[1])
        for invalid in ('load ../x','save a menu extra','step 0','step 4;echo','tap bogus 2 3','write 0 4'):
            with self.assertRaises(ValueError):
                launch_replay.package(commands=[invalid])


if __name__ == '__main__':
    unittest.main()
