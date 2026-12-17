"""Synthetic tests for the R6 export policy without invoking RPCS3."""
import unittest
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
import video


def sample():
    """Smallest PPU fixture with the actual R5 video and guard boundaries."""
    return dict(ppu_pages4k="16+1,851969+256,852227+4,852233+2",
                vm_flags4k="16:0,1:129,786415:0,59904:163,5632:0,1:128,256:131,"
                           "2:128,4:131,2:128,2:131,1:128,196340:0",
                vm_backing4k="1048576:63", ppu_pause_epoch=3)


class TestVideo(unittest.TestCase):
    """Reject shifted or mismatched video before arming any request."""

    def test_plan(self):
        """Verify the static bounds and refuse an unbacked or partial extent."""
        s = sample()
        facts, token = video.plan("scene-7", s, s)
        self.assertEqual((facts["videoBytes"], facts["stackGuardPages"], token),
                         (245366784, 6, "scene-7:3"))
        for label in ["scene-8", "../boot-1", "boot-0:3", "scene-7\n"]:
            with self.assertRaises(ValueError):
                video.plan(label, s, s)
        for old, new in [("59904:163,5632", "59903:163,5633"),
                         ("59904:163", "59904:161"), ("2:128", "2:160")]:
            changed = dict(s, vm_flags4k=s["vm_flags4k"].replace(old, new))
            with self.assertRaises(ValueError):
                video.plan("menu-2", changed, changed)
        with self.assertRaises(ValueError):
            video.plan("boot-2", s, dict(s, ppu_pause_epoch=4))

    def test_receipt(self):
        """One synthetic video page isolates the streaming file and receipt checks."""
        s = sample()
        s["vm_flags4k"] = s["vm_flags4k"].replace("59904:163,5632", "1:163,65535")
        block = bytes(4096)
        digest = sha256(block).hexdigest()
        last = dict(s, vm_video=f"boot-0:3:4096:{digest}")
        with patch.object(video, "COUNT", 1), patch.object(Path, "exists", return_value=False), \
             patch.object(Path, "is_symlink", return_value=False), patch.object(Path, "is_file", return_value=True):
            for data in (block, block[:-1], block+b"x", b"x"+block[1:]):
                with patch.object(Path, "open", return_value=BytesIO(data)):
                    if data == block:
                        self.assertEqual(video.verify(Path(), "boot-0", s, last)["videoSha256"], digest)
                    else:
                        with self.assertRaises(ValueError):
                            video.verify(Path(), "boot-0", s, last)
