"""Offline diagnostics for native sample records. No display access."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from sampling import native


class TestSamples(unittest.TestCase):
    """/// Check timestamps and indices independently of any encoder."""

    def test_lateness(self):
        """/// A late capture must stay late and cause a B1 failure."""
        log = ''.join(f'[PS3_XSHM] n: {n} pts: {t} begin: {t*1000-1000} end: {t*1000} depth: 0\n'
                      for n,t in enumerate([1000,17667,34334,60000,67668]))
        times = native.stamps(log)
        self.assertEqual(times[3],60000000)
        self.assertGreater(times[3]-times[0]-3*16667000,8333000)
        self.assertIsNot(native.api.command,native.continuous.command)
        for bad in ['n: 2','depth: 0','end: 60000000','pts: 60000']:
            with self.assertRaises(ValueError):
                native.stamps(log.replace(bad,bad.replace(': ',': -')))

    def test_queue(self):
        """/// Refuse a slot collision, repeated index, or an impossible XShm interval."""
        sample = '[PS3_XSHM] n: 0 pts: 100 begin: 1 end: 2 depth: 0\n'
        for bad in [sample*2,sample.replace('depth: 0','depth: 32'),sample.replace('end: 2','end: 0')]:
            with self.assertRaises(ValueError):
                native.stamps(bad)


if __name__=='__main__':
    unittest.main()
