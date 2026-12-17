"""Check package integrity with native artifacts and deliberately damaged copies."""
import argparse
from pathlib import Path
import sys
import unittest

from ps3_package import check, verify

PRODUCTS = Path(__file__).resolve().parents[4]/'builds/helengine-ps3/ps3/harness/iteration/native/00'


class PackageTests(unittest.TestCase):
    """Exercise PPU ELF to debug SELF binding and retained artifact verification."""

    @classmethod
    def setUpClass(cls):
        """Read products once without executing the game."""
        cls.image, cls.normal, cls.fake = [(PRODUCTS/('helengine_ps3.'+suffix)).read_bytes()
                                          for suffix in ('elf','self','fake.self')]
        cls.layout = check(cls.image, cls.normal, cls.fake)

    def test_receipt(self):
        """Compare the published layout, product digests and source assets."""
        self.assertGreater(verify(PRODUCTS)['assets'],0)

    def test_edited_code(self):
        """The ELF and fake SELF must describe the same executable bytes."""
        damaged = bytearray(self.fake)
        damaged[self.layout['fake_offset']] ^= 1
        with self.assertRaises(ValueError):
            check(self.image, self.normal, damaged)

    def test_broken_header(self):
        """An unexpected architecture or missing SELF wrapper must fail."""
        for args in ((self.image[:10],self.normal,self.fake),
                     (self.image,self.normal[:12],self.fake),
                     (self.image,self.normal,self.fake[:-1])):
            with self.assertRaises(ValueError):
                check(*args)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=PRODUCTS)
    PRODUCTS = parser.parse_args().folder
    unittest.main(argv=sys.argv[:1])
