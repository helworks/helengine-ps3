"""Verify R6 before the first launch and again after the container exits."""
import hashlib
import json
from pathlib import Path
import sys

from identity import build_info, require, sha


def verify(root, pin):
    """Bind the executable to its build receipt, private patch, and RSX export markers."""
    data = (root/'build.json').read_bytes()
    require(hashlib.sha256(data).hexdigest() == pin, 'unapproved build receipt')
    binary = root / 'rpcs3'
    name = build_info(data, sha(binary))
    require(name.startswith('ps3vm-' + sha(root/'r6.patch')[:12] + '@'), 'patch mismatch')
    body = binary.read_bytes()
    tags = (name.encode(), b'__emucap_phase_r4', b'vm_flags4k', b'vm_backing4k',
            b'vm_video', b'HELWORKS_PS3_VM_DIR')
    require(body.startswith(b'\x7fELF') and all(t in body for t in tags), 'missing R6 markers')
    return json.loads(data)


if __name__ == '__main__':
    print(json.dumps(verify(Path(sys.argv[1]), sys.argv[2])))
