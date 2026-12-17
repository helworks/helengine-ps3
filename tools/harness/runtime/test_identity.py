"""Offline negative controls for launch binding, configuration and build selection."""
from copy import deepcopy
import json
import unittest

from identity import GAME, owner, profile, build_info


class RuntimeIdentity(unittest.TestCase):
    """Test only admission decisions. A fixture can never launch an emulator."""

    def test_launch(self):
        """Mixed generations and loosely typed flags must not authorize a capture."""
        session = dict(launch_id='launch-abc', launched=True, runtime_instance=dict(
            launch_id='launch-abc', start_frozen=True, content=str(GAME), emulator_pid=30))
        self.assertEqual(owner(session), ('launch-abc', 30))
        for key, value in [('launch_id','launch-def'), ('start_frozen',1), ('content','elsewhere'),
                           ('emulator_pid',False), ('emulator_pid',0)]:
            fake = deepcopy(session)
            fake['runtime_instance'][key] = value
            with self.assertRaises(ValueError):
                owner(fake)

    def test_profile(self):
        """Require the deterministic PPU settings and reject duplicate effective values."""
        raw = (b'  PPU Decoder: Recompiler (LLVM)\n  PPU Threads: 1\n'
               b'  Max CPU Preempt Count: 0\n  Frame limit: "Off"\n')
        self.assertEqual(len(profile(raw)), 64)
        for data in [raw+b'  Frame limit: 60\n', raw.replace(b'LLVM',b'other'),raw[2:]]:
            with self.assertRaises(ValueError):
                profile(data)

    def test_build(self):
        """An official or diagnostic build with a different hash cannot qualify as R5."""
        build = 'ps3vm-929ffe87f44d@rpcs3-2d103407f871'
        raw = json.dumps(dict(build=build, sha256='f'*64))
        self.assertEqual(build_info(raw, 'f'*64), build)
        for data, digest in [(raw, 'e'*64), (raw.replace('ps3vm','ps3phase'), 'f'*64)]:
            with self.assertRaises(ValueError):
                build_info(data, digest)


if __name__ == '__main__':
    unittest.main()
