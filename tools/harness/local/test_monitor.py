"""Offline branch and evidence controls for the interactive PS3 debugger."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from local.debugger import Debugger, Move, Route
from local.monitor import execute
from local import gamepad, movie


def expand(moves):
    """Materialize one chord per flip as an independent input oracle."""
    return [move.chord if i < move.hold else ()
            for move in moves for i in range(move.count)]


class TestRoute(unittest.TestCase):
    """Exercise every cut of a route containing holds, releases and a chord."""

    def setUp(self):
        """Record distinct command ends to make evidence confusion visible."""
        self.moves = [Move(1), Move(4, ('cross',), 2, 'menu'),
                      Move(3, ('up', 'right'), 3), Move(2)]
        self.route = Route('A')
        for i, move in enumerate(self.moves):
            self.route = self.route.branch(self.route.end, move, dict(index=i))

    def test_every_interval(self):
        """Seeking inside a chord never inserts a release or borrows later evidence."""
        pads = expand(self.moves)
        for left in range(len(pads)+1):
            for right in range(left, len(pads)+1):
                path = list(self.route.interval(left, right))
                self.assertEqual(expand([m for m,_ in path]), pads[left:right])
                self.assertEqual([v for _,v in path if v is not None],
                                 [p.evidence for p in self.route.points if left < p.frame <= right])
                if right in (2, 3, 4) and path:
                    self.assertEqual(path[-1][0].phase, '')

    def test_branch(self):
        """Editing partway through a press keeps the original continuation usable."""
        branch = self.route.branch(2, Move(2), dict(index=10))
        self.assertEqual(self.route.end, 10)
        self.assertEqual(expand(p.move for p in branch.points), [(), ('cross',), (), ()])
        self.assertIsNone(branch.points[1].evidence)
        self.assertEqual(branch.end, 4)

    def test_invalid(self):
        """Reject bad inputs and out-of-range targets without dispatching a command."""
        for args in [(0,), (5001,), (True,), (2, ('cross',), 3), (2, ('x','x'), 1), (1, (), 1)]:
            with self.assertRaises(ValueError):
                Move(*args)
        for start, end in [(-1, 2), (0, 11), (6, 5)]:
            with self.assertRaises(ValueError):
                list(self.route.interval(start, end))

    def test_input_witness(self):
        """Reproduce the independent live Code samples either side of a Cross release."""
        self.assertEqual(set(gamepad.BITS.values()), set(range(16)))
        initial = dict(tick=32,held=0,seen=1,released=1,digest=2016168019)
        pressed = gamepad.predict(initial, ('cross',), 2)
        self.assertEqual(pressed, dict(tick=34,held=1,seen=1,released=1,digest=1171320878))
        released = gamepad.predict(pressed, (), 3)
        self.assertEqual(released, dict(tick=37,held=0,seen=1,released=1,digest=2996034308))

    def test_edit_shape(self):
        """An input file cannot direct the editor at other addresses or target a partial move."""
        for args in ((2,(),0,'scene',10), (1,('cross',),1,'scene',10), (1,(),0,'menu',0),
                     (1,(),0,'scene',True), (1,(),0,'scene',-1), (1,(),0,'scene',2**32)):
            with self.assertRaises(ValueError):
                Move(*args)
        move = Move(1,phase='scene',set_tick=0)
        self.assertEqual(move.slice(0,1), move)


class Simulated(Debugger):
    """Simulate only the boot and move boundary to exercise real cursor logic."""

    def __init__(self):
        """Seed a frozen F1 with no native dependencies."""
        self.marks = {}
        self.bad = None
        self.start('A')

    def _boot(self, variant):
        """Restart the test clock."""
        self.frame = 0
        self.valid = True

    def _advance(self, move):
        """Inject a possible register mismatch at one specific stop."""
        self.valid = False
        self.frame += move.count
        self.latest = self._observe(move.phase)

    def _observe(self, phase):
        """Return a repeatable observation for the current frozen frame."""
        sample = dict(png=str(self.frame), registers=self.frame == self.bad)
        if phase:
            sample['phase'] = phase
        return sample


class TestCursor(unittest.TestCase):
    """Test in-memory navigation, branch preservation and rejection of bad replays."""

    def test_conditional_break(self):
        """Cover initial equality, a delayed hit and a bounded miss without overstepping."""
        class Counter(Simulated):
            def registers(self):
                """Use the flip number as a predictable PPU register."""
                return {'cpu.r31': self.frame}

            def _observe(self, phase):
                """Capture the counter at the actual simulation boundary."""
                return super()._observe(phase) | dict(cpu=self.registers())

        d = Counter()
        self.assertEqual(execute(d, 'until cpu.r31 eq 1 5')['advanced'], 0)
        self.assertEqual(execute(d, 'until cpu.r31 ge 0x04 3'),
                         dict(hit=True, field='cpu.r31', value=4, previous=3, frame=4, advanced=3))
        self.assertFalse(execute(d, 'until cpu.r31 lt 1 2')['hit'])
        self.assertEqual(d.frame, 6)
        self.assertEqual(execute(d, 'inspect 5')['observation']['cpu']['cpu.r31'], 5)

    def test_bad_breakpoint(self):
        """Malformed stop conditions never send a step to the guest."""
        d = Simulated()
        for condition in ('cpu.r32 ge 0 1', 'cpu.pc eq -1 2', 'tick eq 0x100000000 4',
                          'tick eq 5 0', 'tick eval 5 2', 'tick lt 1 5001'):
            with self.assertRaises(ValueError):
                execute(d, 'until ' + condition)
        self.assertEqual(d.frame, 1)

    def test_branch_round_trip(self):
        """Navigate away from a cut through a hold and restore an old branch."""
        d = Simulated()
        for line in ('tap cross 4 30','mark full','back 32','mark middle','step 2'):
            execute(d,line)
        self.assertEqual(d.route.end, 5)
        self.assertEqual(execute(d, 'goto full')['png'], '35')
        self.assertEqual(execute(d, 'goto middle')['png'], '3')
        self.assertEqual(execute(d, 'seek 35')['png'], '35')

    def test_divergence(self):
        """A bad intermediate register digest poisons the cursor, even if the target matches."""
        d = Simulated()
        execute(d,'step 3')
        execute(d,'step 2')
        d.bad = 4
        with self.assertRaisesRegex(ValueError, 'registers'):
            execute(d,'replay')
        with self.assertRaisesRegex(ValueError, 'invalidated'):
            execute(d,'mark bad')
        self.assertEqual(execute(d,'start A')['png'], '1')

    def test_invalid_commands(self):
        """Reject unknown, unbounded and malformed requests before moving."""
        d = Simulated()
        execute(d,'mark first')
        for line in ('goto missing','mark first','back 0','seek 0','seek 2','read 0 257',
                     'step -5','tap cross 1 -1','tap bad 1 0','watch 5 1 5001','compare A','start C extra'):
            with self.assertRaises(ValueError):
                execute(d,line)
        self.assertTrue(d.valid)
        self.assertEqual(d.frame,1)

    def test_movie(self):
        """Preserve an incomplete press in a content-bound movie with no private RAM."""
        d = Simulated()
        execute(d, 'tap cross 4 30')
        execute(d, 'seek 3')
        encoded = movie.encode(d, 'interpreter')
        self.assertNotIn(b'registers', encoded)
        variant, edges = movie.decode(encoded, 'interpreter')
        self.assertEqual(variant, 'A')
        self.assertEqual(edges[-1][0], Move(2, ('cross',), 2))
        fresh = Simulated()
        self.assertEqual(movie.play(fresh, encoded, 'interpreter'), d.latest)
        self.assertEqual(fresh.frame, 3)
        fresh.bad = 3
        with self.assertRaisesRegex(ValueError, 'diverged'):
            movie.play(fresh, encoded, 'interpreter')
        self.assertFalse(fresh.valid)

    def test_movie_refusal_before_moving(self):
        """A bad checksum or a different runtime cannot consume a live session."""
        d = Simulated()
        execute(d, 'step 2')
        raw = movie.encode(d, 'interpreter')
        for doc, decoder in [(raw, 'llvm'), (raw[:-1], 'interpreter'),
                             (raw.replace(b'"end":3', b'"end":4'), 'interpreter')]:
            with self.assertRaises(ValueError):
                movie.play(d, doc, decoder)
            self.assertTrue(d.valid)
            self.assertEqual(d.frame, 3)

    def test_edit_in_movie(self):
        """Playback preserves zero and maximum unsigned edits without persisting a pointer."""
        d = Simulated()
        execute(d, 'tick 0')
        execute(d, 'tick 0xffffffff')
        raw = movie.encode(d, 'interpreter')
        self.assertNotIn(b'address', raw)
        _, edges = movie.decode(raw, 'interpreter')
        self.assertEqual([m.set_tick for m,_ in edges], [None,0,0xffffffff])

    def test_no_invented_sample(self):
        """Historical queries report only measured frames and do not reposition the cursor."""
        d = Simulated()
        execute(d, 'step 5')
        with self.assertRaisesRegex(ValueError, 'not sampled'):
            execute(d, 'inspect 3')
        self.assertEqual(execute(d, 'inspect 1')['observation']['png'], '1')
        self.assertEqual(d.frame, 6)


if __name__ == '__main__':
    unittest.main()
