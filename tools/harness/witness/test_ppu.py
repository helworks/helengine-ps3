"""Offline PPU layout, identity and failure-path checks."""
import os
from pathlib import Path
import struct
import unittest

from guest import Guest
from ppu import Binding, verify_pair


class TestWitness(unittest.TestCase):
    """Exercise VM reads against controlled memory and optional retained packages."""

    def setUp(self):
        """Model a single Updateable receiver and a big-endian elapsed field."""
        self.ram = bytearray(0x20000)
        self.guest = Guest(self.read)
        for address, value in [(0x10020, 0x11000), (0x11018, 0x12000),
                               (0x12008, 0x13000), (0x12010, 0x13008), (0x12018, 0x13010),
                               (0x13000, 0x14040), (0x14040, 0x15090), (0x14000, 0x15010)]:
            struct.pack_into('>Q', self.ram, address, value)
        struct.pack_into('>d', self.ram, 0x10260, 1.25)

    def read(self, kind, address, n):
        """Serve only VM requests, allowing an overrun to produce a short response."""
        self.assertEqual(kind, 'vm')
        return bytes(self.ram[address:address+n])

    def test_component(self):
        """Check exact primary and secondary receivers and reject re-used pointers."""
        self.assertEqual(self.guest.component(0x10000, 0x15000), 0x14000)
        self.assertEqual(self.guest.elapsed(0x10260)['elapsedMicros'], 1250000)
        struct.pack_into('>Q', self.ram, 0x12010, 0x13010)
        struct.pack_into('>Q', self.ram, 0x13008, 0x14040)
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            self.guest.component(0x10000, 0x15000)

    def test_invalid_read(self):
        """Reject unmapped, overlong, RSX and unaligned requests."""
        for address in (0, 0x1ffff, 0xc0000000, 0x10001):
            with self.assertRaises(ValueError):
                self.guest.pointer(address)
        with self.assertRaises(ValueError):
            self.guest.block(0x1fffe, 8)

    def test_text(self):
        """Require a complete inline string with terminator and nullness flag."""
        struct.pack_into('>Q', self.ram, 0x16000, 0x17000)
        struct.pack_into('>QQ', self.ram, 0x17070, 0x17080, 8)
        self.ram[0x17080:0x17088] = b'RESULT 4'
        self.assertEqual(self.guest.text(0x16000), 'RESULT 4')
        self.ram[0x17088] = 1
        with self.assertRaisesRegex(ValueError, 'terminator'):
            self.guest.text(0x16000)

    def test_scene(self):
        """Bind one simulated frame and reject a stale HUD or the opposite multiplier."""
        obj = Binding.__new__(Binding)
        obj.core, obj.tables, obj.gain = 0x18000, {'scene': 0x15000}, 3
        struct.pack_into('>Q', self.ram, obj.core, 0x10000)
        struct.pack_into('>Q', self.ram, 0x14010, 0x10000)
        struct.pack_into('>I', self.ram, 0x1404c, 6)
        struct.pack_into('>Q', self.ram, 0x14080, 0x19000)
        struct.pack_into('>I', self.ram, 0x19008, 7)
        for i, label in enumerate((b'GAME UPDATES 7', b'REV 1  GAIN 3', b'RESULT 22')):
            base = 0x16000+i*256
            struct.pack_into('>Q', self.ram, 0x14090+i*8, base)
            struct.pack_into('>QQ16s', self.ram, base+112, base+128, len(label), label)
        self.assertEqual(obj.sample(self.read, 'scene')['result'], 22)
        obj.gain = 5
        with self.assertRaisesRegex(ValueError, 'HUD'):
            obj.sample(self.read, 'scene')
        obj.gain = 3
        struct.pack_into('>I', self.ram, 0x19008, 8)
        with self.assertRaisesRegex(ValueError, 'HUD'):
            obj.sample(self.read, 'scene')

    @unittest.skipUnless(os.getenv('PS3_WITNESS_PAIR'), 'native A/B pair unavailable')
    def test_pair(self):
        """Verify real primary and secondary update entries and reject cross-version reads."""
        base = Path(os.environ['PS3_WITNESS_PAIR'])
        a, b = [Binding(base/name) for name in ('00', '01')]
        self.assertEqual((a.gain, b.gain), (3, 5))
        self.assertEqual(verify_pair(a, b)['shiftAddress'], a.regions['present'][0]+52)
        with self.assertRaises(ValueError):
            verify_pair(b, a)
        for obj in (a, b):
            self.assertEqual(obj.code(lambda kind, p, n: obj.elf.read(p, n, True)), obj.describe())
        with self.assertRaises(ValueError):
            a.code(lambda kind, p, n: b.elf.read(p, n, True))


if __name__ == '__main__':
    unittest.main()
