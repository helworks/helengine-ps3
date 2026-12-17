"""/// Offline tests of the Frames transport and multi-launch review."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import proof
from evidence import BRANCHES,compare,criteria,video
from synthetic import Recorder,PINS,create


def lease():
    """/// Restrict archives and transient encodes to the supplied Sweet Storage folder."""
    path = Path(os.environ['HELWORKS_SWEET_TEMP'])
    if path.resolve(strict=True)!=path or path.parent!=Path('C:/sweet-temp'):
        raise ValueError('expected Sweet Storage')
    return path


class FramesTests(unittest.TestCase):
    """/// Compare all four starts and require native evidence for every assertion."""

    def test_route(self):
        """/// Consume the complete sealed archive and reject a different frozen destination."""
        with TemporaryDirectory(dir=lease()) as temp, patch.object(video,'COUNT',1), \
                patch.object(video,'STACK',[(128,1),(131,256)]):
            folder = Path(temp)
            timer = Recorder()
            timer.wait(.5)
            for i,name in enumerate(BRANCHES):
                create(folder/name,name,i,timer)
            reports = proof.review(folder,dict(criteria(),platform='ps3',feature='frameStep',pins=PINS))
            self.assertEqual(sum(len(r['samples']) for r in reports.values()),49)
            events = proof.FramesTimeline(dict(origin=0)).build(reports)
            self.assertEqual(len([e for e in events if e['type']=='check']),40)
            reports['A2']['samples'][1]['stateSha256'] = 'b'*64
            with self.assertRaisesRegex(ValueError,'F11'):
                compare(reports)


if __name__=='__main__':
    unittest.main()
