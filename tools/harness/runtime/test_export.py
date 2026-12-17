"""Ensure evidence archives contain only the intended captures."""
import json
import os
from pathlib import Path
import tarfile
import tempfile
import unittest

from export import archive, sha


class ArchiveTest(unittest.TestCase):
    """Exercise the four-generation contract with small records."""

    def test_frames(self):
        """Recover all sample trees and exclude local profiles and caches."""
        with tempfile.TemporaryDirectory(dir=os.environ['HELWORKS_SWEET_TEMP']) as folder:
            out = Path(folder)
            root = out/'capture'
            root.mkdir()
            names = set()
            for name in ('A1','B1','B2','A2'):
                branch = root/name
                sample = branch/'s00/vm-video'
                sample.mkdir(parents=True)
                (branch/'machine').mkdir()
                (branch/'machine/secret').write_bytes(b'private')
                record = sample/'boot-0.bin'
                record.write_bytes(name.encode())
                key = record.relative_to(branch).as_posix()
                (branch/'hashes.json').write_text(json.dumps({key:sha(record)}))
                names.update([name+'/'+key,name+'/hashes.json'])
            path = out/'evidence.tar.gz'
            archive(root,path,True)
            with tarfile.open(path) as bundle:
                self.assertEqual(set(bundle.getnames()),names)
            record.write_bytes(b'wrong')
            with self.assertRaisesRegex(ValueError,'digest'):
                archive(root,out/'other.tar.gz',True)


if __name__=='__main__':
    unittest.main()
