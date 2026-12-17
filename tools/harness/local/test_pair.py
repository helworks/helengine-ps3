"""Offline controls for the PS3 Code A/B monitor."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local.pair import Fork, check_pair


def sample(revision, gain):
    """Expose only the player fields required by the comparison."""
    return SimpleNamespace(valid=True,frame=194,client=SimpleNamespace(launch_id=revision),
                           route=SimpleNamespace(variant=revision),
                           latest=dict(tick=101, gain=gain, result=gain*101+1, png=revision,
                                       elapsedRaw='123', scenario=6, tickAddress=0x10010))


class Pair(unittest.TestCase):
    """A matching Tick alone cannot prove two builds ran on the same route."""

    def test_switch_verifies_parked_branch(self):
        """An altered guest, input or generation cannot become the selected branch."""
        first, second = sample('A',3), sample('A',3)
        second.client.launch_id = 'second'
        for p in (first,second):
            p.latest['registers'] = 'ppu'
            p._observe = lambda phase: dict(first.latest)
        pair = Fork([first,second], 'A')
        with ThreadPoolExecutor(2) as pool, patch('local.pair.dispatch',return_value=1), \
                patch('local.pair.gamepad.fields',return_value=1):
            pair.send(pool,None)
            with self.assertRaises(ValueError):
                pair.send(pool,'use 1')
            pair.send(pool,'fork')
            self.assertEqual(pair.send(pool,'use 2')['active'],2)
            pair.pads[0] = 0
            with self.assertRaisesRegex(ValueError,'pad changed'):
                pair.send(pool,'use 1')
            pair.pads[0] = 1
            first._observe = lambda phase: dict(first.latest,registers='changed')
            with self.assertRaisesRegex(ValueError,'guest changed'):
                pair.send(pool,'use 1')
            first.client.launch_id = 'new'
            with self.assertRaisesRegex(ValueError,'lost branch'):
                pair.send(pool,'use 1')
            self.assertEqual(pair.active,1)

    def test_compare(self):
        """Ignore run-local IDs only after requiring independent players."""
        players = sample('A',3),sample('B',5)
        self.assertEqual(check_pair(players)['results'], [304,506])
        players[1].client.launch_id = 'A'
        with self.assertRaises(ValueError):
            check_pair(players)

    def test_mismatched(self):
        """Reject stale output, different clocks, wrong guest fields and identical images."""
        for key, bad in [('elapsedRaw','124'), ('tickAddress',43), ('tick',102), ('scenario',1),
                         ('png','A'), ('result',304), ('gain',3)]:
            players = sample('A',3),sample('B',5)
            players[1].latest[key] = bad
            with self.assertRaises(ValueError):
                check_pair(players)
