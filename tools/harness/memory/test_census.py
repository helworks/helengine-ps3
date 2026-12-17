"""Negative controls for the VM metadata admission."""
import unittest
from census import verify


def fixture():
    """One PPU page, one unreadable page and one excluded video page."""
    return dict(ppu_pages4k="16+1",
                vm_flags4k="16:0,1:129,1:128,786414:0,1:131,262143:0",
                vm_backing4k="16:1,2:63,786414:1,1:63,262143:0")


class Tests(unittest.TestCase):
    """Check byte boundaries and reject a changed mapping before any read."""

    def test_boundaries(self):
        """The video is counted separately even with a readable alias."""
        result = verify(fixture(), fixture())
        self.assertEqual(result["plannedBytes"], 4096)
        self.assertEqual(result["pages"]["videoReadableAlias"], 1)
        self.assertEqual(result["pages"]["allocatedNoReadAlias"], 1)
        self.assertFalse(result["coverage_complete"])

    def test_reject(self):
        """Reject map drift, aliases without proof, overflow and unsafe addresses."""
        orig = fixture()
        for key in orig:
            with self.assertRaises(ValueError):
                verify(orig, dict(orig, **{key: "invalid"}))
        for change in (dict(ppu_pages4k="16+2"), dict(vm_flags4k="1048575:0"),
                       dict(vm_flags4k="1:0,1048575:0"), dict(vm_backing4k="overflow"),
                       dict(vm_backing4k="1048576:31"), dict(vm_backing4k="1048576:61"),
                       dict(vm_flags4k="917504:0,1:131,131071:0", ppu_pages4k="917504+1",
                            vm_backing4k="1048576:63")):
            altered = dict(orig, **change)
            with self.assertRaises(ValueError):
                verify(altered, altered)


if __name__ == "__main__":
    unittest.main()
