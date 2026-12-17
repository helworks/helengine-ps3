"""Offline checks for the private review channel. No SSH, Docker or live sessions."""
from hashlib import sha256
import io
import json
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch, MagicMock

import relay


class ServerReplay(unittest.TestCase):
    """Reject changes to a source receipt, media bytes or capture generation."""

    def setUp(self):
        """Construct an independent binary stream for each pass."""
        lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
        folder = tempfile.TemporaryDirectory(dir=lease)
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        env = patch.dict(os.environ,HELWORKS_SSH_TARGET='helena@192.168.15.12')
        env.start()
        self.addCleanup(env.stop)

    def invoke(self, reviewing=False, pin='a'*64, extra=b'', bad=False):
        """A fake process supplies only the four media files with their original hashes."""
        files = {name:name.encode() for name in relay.MEDIA}
        doc = dict(archive=pin,policy='b'*64,mode='frames',report={'A1':1},tools=relay.TOOLS,
                   media={n:sha256(b).hexdigest() for n,b in files.items()})
        stream = json.dumps(doc).encode()+b'\n'
        for data in files.values():
            stream += str(len(data)).encode()+b'\n'+(bytes(len(data)) if bad else data)
        child = MagicMock(stdin=io.BytesIO(),stdout=io.BytesIO(stream+extra))
        child.wait.return_value = 0
        with patch('relay.subprocess.Popen') as create:
            create.return_value.__enter__.return_value = child
            return relay.receive(self.folder,'frames','b'*64,'a'*64,reviewing)

    def test_replay(self):
        """Require byte-identical fresh observations in both passes."""
        self.assertEqual(self.invoke(),self.invoke(True))
        self.assertEqual({p.name for p in self.folder.iterdir()},set(relay.MEDIA)|{'remote.json'})
        with self.assertRaisesRegex(ValueError,'changed media'):
            self.invoke(True,bad=True)
        with self.assertRaisesRegex(ValueError,'failed storage'):
            self.invoke(True,extra=b'extra')

    def test_unbound(self):
        """Refuse an unrelated archive before opening output files."""
        with self.assertRaisesRegex(ValueError,'unbound'):
            self.invoke(pin='c'*64)
        self.assertFalse(list(self.folder.iterdir()))


if __name__=='__main__':
    unittest.main()
