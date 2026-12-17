"""Offline controls for the R7 replay diagnostic. No live guest, files or network required."""
import hashlib
import io
import json
from pathlib import Path
import tarfile
import unittest

import launch_repeat
from repeat import BRANCHES, FRAMES, compare, digest
from review import review


def fixture():
    """Keep all dimensions independent so that any ignored field will be visible."""
    return {mode:[dict(frame=f, ticks=10*f, ppu=digest(f), flags=digest(2), backing=digest(3),
                       pages=digest(4), ram=digest(5), video=digest(6), vmBytes=4096, videoBytes=8192)
                  for f in FRAMES] for mode in BRANCHES}


class Repeat(unittest.TestCase):
    """Preserve split-press errors, negative controls and guest layout differences."""

    def test_difference(self):
        """One differing datum at any point must appear in the right branch and frame."""
        for field in fixture()['reference'][0].keys()-{'frame'}:
            for i, f in enumerate(FRAMES):
                case = fixture()
                case['split'][i][field] = 'changed'
                diff = compare(case)
                self.assertEqual(diff['split'][str(f)], [field])
                self.assertFalse(any(diff['repeat'].values()))

    def test_missing(self):
        """Never count a truncated branch or a missing field as equality."""
        case = fixture()
        del case['repeat'][1]['ram']
        with self.assertRaises(ValueError):
            compare(case)
        case = fixture()
        case['split'].pop()
        with self.assertRaises(ValueError):
            compare(case)
        with self.assertRaises(ValueError):
            compare({})

    def test_offline_recipe(self):
        """Exercise packaging and confirm the audit launcher retained its isolation and lock."""
        pin, raw = launch_repeat.kit()
        self.assertEqual(pin, '61324ef22f2f227fb51906ddaffdcf8a22237e67be49955501012abd19f2efd7')
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            self.assertEqual(set(archive.getnames()), {'recipe.sha256','run.sh','session.py','repeat.py'})
            self.assertEqual(hashlib.sha256(archive.extractfile('recipe.sha256').read()).hexdigest(), pin)
            script = archive.extractfile('run.sh').read().decode()
            for fragment in ('--network none', '--read-only', 'flock -n 9', 'PS3_PROBE_SHA256=',
                             '--cap-drop=ALL', 'dst=/audit,readonly', 'timeout -k 10 1200'):
                self.assertIn(fragment, script)
            for file in ('session.py','repeat.py'):
                compile(archive.extractfile(file).read(), file, 'exec')

    def test_redacted_report(self):
        """Check the real summary and reject an edited digest even with a recomputed diff."""
        raw = Path(__file__).with_name('r7-result.json').read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(),
                         '184ed7f032127d531498428d8786d02d4a67ce3bbdeb5fac86e29d041429ffcc')
        doc = json.loads(raw)
        self.assertEqual(review(doc)['bytesPerSample'], [262496256])
        doc['observations']['split'][2]['ram'] = 'a'*64
        doc['differences'] = compare(doc['observations'])
        with self.assertRaisesRegex(ValueError, 'replay mismatch'):
            review(doc)


if __name__ == '__main__':
    unittest.main()
