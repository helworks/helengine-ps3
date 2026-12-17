"""In-memory negative controls for PS3 state transport."""
from hashlib import sha256
import io
import json
import unittest
from unittest.mock import Mock

from audit import source_audit
from envelope import verify


class Envelope(unittest.TestCase):
    """Reject ambiguous metadata and divergent state, content, frame or producer."""

    def setUp(self):
        """Construct deliberately synthetic bytes in the Rust struct field order."""
        self.data = b'EMUCAPP1\x05rpcs3'+(125).to_bytes(8,'little')+b'fixture'
        content = dict(scope='file', algorithm='sha256', digest='a'*64, size=4096)
        state = dict(bytes=len(self.data), sha256=sha256(self.data).hexdigest())
        body = dict(format='emucap-state-binding', version=1,
                    binding=dict(adapter='rpcs3', system='ps3', content=content),
                    state=state, saved_launch_id='test')
        raw = json.dumps(body, separators=(',', ':')).encode()
        self.record = json.dumps(dict(body, digest=sha256(b'emucap-state-binding/1\0'+raw).hexdigest())).encode()
        self.expected = dict(frame=125, launch='test', content=content, state_sha256=state['sha256'])

    def test_envelope_only(self):
        """A well-formed transport alone cannot qualify an opaque payload."""
        self.assertFalse(verify(io.BytesIO(self.data), self.record, **self.expected)['qualification'])

    def test_identity(self):
        """Check independent witnesses even when the record has a valid digest."""
        for delta in (dict(frame=124), dict(launch='other'), dict(state_sha256='b'*64),
                      dict(content=dict(self.expected['content'],digest='c'*64))):
            with self.assertRaises(ValueError):
                verify(io.BytesIO(self.data), self.record, **(self.expected | delta))

    def test_corruption(self):
        """Reject truncated data, header substitution and duplicate JSON keys."""
        for data in (self.data[:14],self.data[:-1],self.data.replace(b'rpcs3', b'other')):
            with self.assertRaises(ValueError):
                verify(io.BytesIO(data),self.record,**self.expected)
        for record in (b'{"version":1,'+self.record[1:],self.record.replace(b'"version": 1',b'"version": true')):
            with self.assertRaises(ValueError):
                verify(io.BytesIO(self.data),record,**self.expected)

    def test_changed_source(self):
        """Changes in RPCS3 require a new source audit."""
        folder = Mock()
        folder.__truediv__ = Mock(return_value=Mock())
        folder.__truediv__.return_value.read_bytes.return_value = b'changed'
        with self.assertRaisesRegex(ValueError,'System.cpp'):
            source_audit(folder)
