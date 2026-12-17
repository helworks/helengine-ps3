"""Independent offline validation of a frozen PS3 producer envelope, never of guest execution."""

from hashlib import sha256
import json
import re


def unique(pairs):
    """Reject duplicate fields in the sidecar before comparing the canonical document."""
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate binding field')
    return result


def verify(stream, record, *, launch, content, frame, state_sha256):
    """Bind an EMUCAPP1 stream to independent launch, frame and save reply observations."""
    magic = b'EMUCAPP1\x05rpcs3'
    header = stream.read(len(magic)+8)
    if (len(header) != len(magic)+8 or not header.startswith(magic) or type(frame) is not int
            or int.from_bytes(header[-8:], 'little') != frame):
        raise ValueError('wrong frame or producer')
    size = len(header)
    digest = sha256(header)
    while block := stream.read(1024*1024):
        size += len(block)
        if size > 2**31:
            raise ValueError('state exceeds producer limit')
        digest.update(block)
    if size == len(header) or digest.hexdigest() != state_sha256:
        raise ValueError('empty or changed snapshot')
    if (not isinstance(launch, str) or not launch or not isinstance(content['scope'], str)
            or not content['scope'] or content['algorithm'] != 'sha256'
            or not re.fullmatch('[0-9a-f]{64}', content['digest'])
            or type(content['size']) is not int or not 0 < content['size'] <= 2**36):
        raise ValueError('invalid launch identity')
    medium = {k:content[k] for k in ('scope','algorithm','digest','size')}
    body = dict(format='emucap-state-binding', version=1,
                binding=dict(adapter='rpcs3', system='ps3', content=medium),
                state=dict(bytes=size, sha256=state_sha256), saved_launch_id=launch)
    serialized = json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode()
    body['digest'] = sha256(b'emucap-state-binding/1\0'+serialized).hexdigest()
    if len(record) > 65536 or json.dumps(json.loads(record.decode('utf8'), object_pairs_hook=unique),
                                         sort_keys=True) != json.dumps(body, sort_keys=True):
        raise ValueError('binding does not match observed save')
    return dict(envelopeVerified=True, qualification=False, bytes=size, frame=frame)
