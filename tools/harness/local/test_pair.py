"""Offline controls for the PS3 Code A/B monitor."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from local.pair import check_pair


def sample(revision, gain):
    """Expose only the player fields required by the comparison."""
    return SimpleNamespace(valid=True,frame=194,client=SimpleNamespace(launch_id=revision),
                           route=SimpleNamespace(variant=revision),
                           latest=dict(tick=101, gain=gain, result=gain*101+1, png=revision,
                                       elapsedRaw='123', scenario=6, tickAddress=0x10010))


class Pair(unittest.TestCase):
    """A matching Tick alone cannot prove two builds ran on the same route."""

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
