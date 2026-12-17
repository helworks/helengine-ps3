"""Run only the standalone host probe inside the assigned Sweet Storage directory."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from review import review
from methods import differences, stream

BASE = [80,0,60,0,0]
KEYS = ('CPU_READ_TICKS','RSX_METHOD_TICKS','FLIP_HZ','RAM_CUT_MIB','VRAM_CUT_MIB')


def run(path, profile, deterministic=True):
    """Launch the isolated C++ test with no inherited tuning settings."""
    env = dict(HELWORKS_RSX_TRACE=str(path))
    if deterministic:
        env['EMUCAP_RPCS3_DETERMINISTIC'] = '1'
    env.update({'HELWORKS_'+key:str(value) for key,value in zip(KEYS,profile)})
    return subprocess.run([os.environ['HELWORKS_TEST_PROBE']], env=env, timeout=4,
                          text=True, capture_output=True)


class TraceTest(unittest.TestCase):
    """Validate synthetic samples, tampering detection and bounded controls."""

    def setUp(self):
        """Reserve fresh output names under the caller's own lease."""
        root = Path(os.environ['HELWORKS_SWEET_TEMP']).resolve(strict=True)
        self.assertEqual(root.parent, Path('/mnt/c/sweet-temp'))
        temp = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_words(self):
        """Reject changes of order, framing, length or digest before attributing value changes."""
        path = self.folder/'sample'
        run(path,BASE).check_returncode()
        original = list(stream(path,review(path,BASE,1)['sha256']))
        self.assertEqual(original,[(1,0x1808,4),(1,0x1808,0)])
        self.assertEqual(differences(original,original)['frames'],0)
        self.assertEqual(differences(original,original[::-1])['byOffset'],{'0x1808':2})
        for last in ((2,0x1808,0),(1,0x180c,0)):
            with self.assertRaises(ValueError):
                differences(original,[original[0],last])
        with self.assertRaises(ValueError):
            differences(original,original[1:])
        with self.assertRaises(ValueError):
            list(stream(path,'0'*64))

    def test_costs(self):
        """Check charges, memory sizes and actual FIFO byte offsets at both extremes."""
        for i,p in enumerate((BASE,[40,1,30,1,2],[320,800,120,64,64])):
            path = self.folder/str(i)
            result = run(path,p)
            result.check_returncode()
            self.assertEqual(list(map(int,result.stdout.split())),[(213-p[3])<<20,(249-p[4])<<20,p[0]+2*p[1]])
            evidence = review(path,p,1)
            self.assertEqual(evidence['registerCounts'],{'0x1808':2})
            self.assertEqual(evidence['frames'][0]['draws'],1)
            self.assertFalse(evidence['qualification'])
            self.assertEqual(run(path,p).returncode,64)

    def test_bounds(self):
        """Reject malformed, missing and out-of-range fields before creating output."""
        path = self.folder/'bad'
        for profile in (BASE[:-1],['080',*BASE[1:]],['40x',*BASE[1:]]):
            self.assertEqual(run(path,profile).returncode,64)
        for i,v in enumerate((39,801,121,65,65)):
            p = BASE.copy()
            p[i]=v
            self.assertEqual(run(path,p).returncode,64)
        self.assertEqual(run(path,BASE,False).returncode,64)
        self.assertFalse(path.exists())

    def test_mutation(self):
        """Confirm the reviewer rejects incomplete frames, wrong budgets and invalid times."""
        path = self.folder/'sample'
        run(path,BASE).check_returncode()
        original = path.read_bytes()
        for before,after in ((b'D\n',b''),(b'6152',b'6153'),(b'1333334',b'1333333'),
                             (b'223346688',b'223346687'),(b'F 1',b'F 2')):
            self.assertIn(before,original)
            path.write_bytes(original.replace(before,after))
            with self.assertRaises(ValueError):
                review(path,BASE,1)

    def test_time_trace(self):
        """Check independent clock totals and matching flip boundaries across two samples."""
        path = self.folder/'sample'
        run(path,BASE).check_returncode()
        with path.open('ab') as trace:
            trace.write(b'F 2 0 0 0 1 1333334 2666667\n')
        clock = self.folder/'time'
        rows = ''.join(f'EMUCAP_TIME flip={i} det=1 host_us={i*5} tb={tick} mftb=80 mftb_reads=1 '
                       f'sys_us=0 sys_reads=0 cur_s=0 cur_ns=0 cur_reads=0 usleep_us=0 usleep_calls=0 vblank={i}\n'
                       for i,tick in enumerate((1333334,2666667),1))
        clock.write_text(rows)
        self.assertEqual(review(path,BASE,2,clock)['frames'][1]['hostDeltaUs'],5)
        for field in ('mftb_reads=1','vblank=2','tb=2666667','flip=2','det=1','usleep_us=0'):
            clock.write_text(rows.replace(field,field+'9'))
            with self.assertRaises(ValueError):
                review(path,BASE,2,clock)


if __name__=='__main__':
    unittest.main()
