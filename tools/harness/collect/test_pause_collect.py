"""Offline controller tests using the R4 simulated MCP guest and no display."""
import os
from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
DOCS = HERE.parents[3]/"docs/codex/platform-resume/ps3-pause"
sys.path[:0] = [str(HERE), str(HERE.parent/"memory"), str(DOCS/"free-20261215")]
import pause_collect as c
import census
import video
from test_free import Sim, r

OWNER = ("launch-cube", 140, "ps3vm-123456789abc@rpcs3-2d103407f871")
SHA = "8"*64


class Pilot(unittest.TestCase):
    """Model only frame advancement, clocks and capture boundaries."""
    def setUp(self):
        """Require a private Sweet Storage lease for all synthetic evidence."""
        temp = tempfile.TemporaryDirectory(dir=os.environ["HELWORKS_SWEET_TEMP"])
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.guest = Sim()
        self.clock = 0
        self.video = Mock()
        for rule in (patch.object(r, "OWNER", OWNER), patch.dict(os.environ, PS3_PROBE_SHA256=SHA),
                     patch.dict(sys.modules, {"video": self.video})):
            rule.start()
            self.addCleanup(rule.stop)

    def wait(self, seconds):
        """Simulate polling delays with ten observations per second."""
        self.clock += max(100_000_000, int(seconds*1e9))

    def args(self):
        """Return the same arguments as the private runner."""
        return self.guest.send, OWNER, self.folder, SHA, self.wait, lambda:self.clock

    def test_census(self):
        """Collect four paired status observations without touching VM contents."""
        call = Mock(wraps=self.guest.send)
        with patch("census.verify", return_value={}) as verify:
            c.census(call, *self.args()[1:])
        self.assertEqual(verify.call_count, 3)
        self.assertIsNone(c.v.read(self.folder/"census.json")[0]["coverage"])
        self.assertEqual([e["frame"] for e in c.v.read(self.folder/"census.json")], [0,1,125,260])
        self.assertTrue(all(row.args[0] in ("tap","step","status") for row in call.call_args_list))

    def test_unsafe_map(self):
        """Abort at the first status, before get_state or read_memory."""
        self.guest.send("step", {"count":1})
        call = Mock(wraps=self.guest.send)
        with self.assertRaisesRegex(ValueError, "missing or unstable"):
            c.sweep(call, OWNER, self.folder, "boot", 0, 1, census.verify)
        call.assert_called_once_with("status", {})
        self.video.arm.assert_not_called()

    def test_missing_export(self):
        """Reject closing status with no video export, even when reads completed."""
        self.guest.send("step", {"count":1})
        with self.assertRaisesRegex(ValueError, "missing video export"):
            c.sweep(self.guest.send, OWNER, self.folder, "boot", 0, 1, Mock())
        self.video.arm.assert_called_once()
        self.video.verify.assert_not_called()

    def test_one_backing_page(self):
        """Exercise the real request and receipt protocol with one synthetic video page."""
        guest = self.guest
        guest.send("step", {"count":1})
        directory = self.folder/"vm-video"
        directory.mkdir(mode=0o700)
        data = bytes(range(256))*16

        def respond(method, args):
            """Simulate only RPCS3's status-triggered write, leaving verification intact."""
            reply = guest.send(method,args)
            if method != "status":
                return reply
            reply.update(ppu_pages4k="16+1", vm_flags4k="16:0,1:131,786415:0,1:163,262143:0",
                         vm_backing4k="1048576:59")
            request = directory/"request"
            if request.exists():
                token = request.read_text(encoding="ascii")
                self.assertEqual(token, f'boot-0:{reply["ppu_pause_epoch"]}')
                request.rename(directory/"received")
                (directory/"boot-0.bin").write_bytes(data)
                reply["vm_video"] = f"{token}:4096:{sha256(data).hexdigest()}"
            return reply

        with patch.dict(sys.modules, {"video":video}), patch.object(video,"COUNT",1), \
                patch.object(video,"STACK",[]):
            facts = c.sweep(respond, OWNER, self.folder, "boot", 0, 1, census.verify)
        self.assertEqual(facts["videoSha256"], sha256(data).hexdigest())
        self.assertEqual(facts["videoBytes"], 4096)

    def test_full(self):
        """Verify all marks, stable holds, repeat pauses and moving spans in one run."""
        rec = Mock()
        rec.mark.side_effect = range(48)
        rec.bind.side_effect = lambda pid:self.assertEqual(self.guest.frame, 1)
        pending = []

        def respond(method, args, **kwargs):
            """Consume each armed request on exactly the following frozen status."""
            response = self.guest.send(method, args, **kwargs)
            if pending:
                self.assertEqual(method, "status")
                response["vm_video"] = pending.pop()
            return response

        def verify(folder, label, first, last):
            """Supply the old fixture's byte plan while retaining real VM stream writes."""
            self.assertEqual(folder, self.folder)
            self.assertEqual(last["vm_video"], label)
            self.assertEqual(first["ppu_pages4k"], last["ppu_pages4k"])
            return dict(plannedBytes=sum(size for _,size in c.vm.blocks(first["ppu_pages4k"])))
        self.video.arm.side_effect = lambda folder,label,first:pending.append(label)
        self.video.verify.side_effect = verify
        with patch("census.verify") as verified:
            c.collect(respond, *self.args()[1:], rec)
        self.assertEqual(verified.call_count, 24)
        names = tuple(f"vm-video/{row.args[1]}.bin" for row in self.video.arm.call_args_list)
        self.assertEqual(names, c.BACKING)
        self.assertEqual(len(set(c.FULL)), 83)
        rec.bind.assert_called_once_with(OWNER[1])
        marks = c.v.read(self.folder/"marks.json")
        self.assertEqual(len(marks), 24)
        self.assertEqual(len(c.v.read(self.folder/"coverage.json")), 24)
        for i, origin in enumerate((1,125,420)):
            frames = [row["frame"] for row in marks[i*8:i*8+8]]
            self.assertEqual(frames, [origin]+[origin+3]*6+[origin+31])

    def test_refused_step_must_not_freeze(self):
        """A rejected command cannot silently stop the running guest."""
        self.guest.cleanup = True
        with patch.object(c, "sweep", return_value={}), self.assertRaisesRegex(ValueError,"disturbed"):
            rec = Mock()
            rec.mark.side_effect = range(48)
            c.collect(*self.args(), rec)


if __name__ == "__main__":
    unittest.main()
