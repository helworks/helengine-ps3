"""Offline cache isolation and interrupted session regression tests."""
import json
import os
from pathlib import Path
import tempfile
import unittest

import dev_cache as cache


class CacheTest(unittest.TestCase):
    """Never launch Docker, RPCS3 or read an actual game cache."""

    def setUp(self):
        """Use a separate disposable writer and empty destination."""
        self.lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
        folder = tempfile.TemporaryDirectory(dir=self.lease)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_abort_and_retry(self):
        """A failed run cannot modify a successful generation."""
        with cache.transaction(self.root,'v',self.lease) as path:
            (path/'one').write_bytes(b'a')
        with self.assertRaises(RuntimeError):
            with cache.transaction(self.root,'v',self.lease) as path:
                (path/'one').write_bytes(b'failed')
                raise RuntimeError('stop failed')
        with cache.transaction(self.root,'v',self.lease) as path:
            self.assertEqual((path/'one').read_bytes(),b'a')
        with self.assertRaisesRegex(ValueError,'stale'):
            with cache.transaction(self.root,'other',self.lease):
                self.fail('stale generation was exposed')

    def test_legacy(self):
        """Ignore uncommitted additions, never consume modified files."""
        old = self.root/'cache'
        old.mkdir()
        (old/'one').write_bytes(b'a')
        doc = dict(key='v',hashes=cache.tree(old))
        (self.root/'manifest.json').write_text(json.dumps(doc))
        (old/'untrusted').write_bytes(b'failed')
        with cache.transaction(self.root,'v',self.lease) as path:
            self.assertEqual(cache.tree(path),doc['hashes'])
        (old/'one').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError,'changed'):
            with cache.transaction(self.root,'v',self.lease):
                self.fail('modified cache was exposed')


if __name__=='__main__':
    unittest.main()
