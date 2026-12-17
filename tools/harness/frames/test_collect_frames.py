"""Offline Frames transport and storage tests. No emulator or video process."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

HERE = Path(__file__).resolve().parent
DOCS = HERE.parents[3]/"docs/codex/platform-resume/ps3-pause"
sys.path[:0] = [str(HERE), str(HERE.parent/"memory"), str(HERE.parent/"collect"),
                str(DOCS/"free-20261215")]
import collect_frames as c
from test_free import Sim, r

OWNER = ("launch-frames", 140, "ps3vm-123456789abc@rpcs3-2d103407f871")
SHA = "7"*64


class Frames(unittest.TestCase):
    """Exercise control flow and sealed archives against a deterministic synthetic guest."""

    def setUp(self):
        """Simulate R6 metadata while preserving the historical guest's frame behavior."""
        self.guest = Sim()
        self.log = []
        self.clock = 0
        for rule in (patch.object(r, "OWNER", OWNER), patch.dict(os.environ, PS3_PROBE_SHA256=SHA)):
            rule.start()
            self.addCleanup(rule.stop)

    def wait(self, seconds):
        """Model monotonic time independently of the guest counter."""
        self.clock += int(seconds*10**9)

    def call(self, name, args, *, rejection=False):
        """Return exact count acknowledgements and the expected three parameter errors."""
        self.log.append((name,args))
        if name=="step" and args["count"] in c.INVALID:
            self.assertTrue(rejection)
            message = c.INVALID[args["count"]]
            return message if args["count"] else dict(error=dict(code="bad_params", message=message))
        reply = self.guest.send(name, args, rejection=rejection)
        if name=="step" and not rejection:
            reply.update(requested=args["count"], count=args["count"])
        return reply

    def simulate(self, mode, call, take):
        """Start a fresh branch with a fake recorder bound at exactly F1."""
        self.guest = Sim()
        bind = Mock(side_effect=lambda pid:self.assertEqual(self.guest.frame, 1))
        c.route(call, OWNER, mode, take, bind, self.wait, lambda:self.clock)
        bind.assert_called_once_with(OWNER[1])

    def test_branches(self):
        """All four branches reach the same two checkpoints using the assigned counts."""
        for mode in c.MODES:
            samples = []
            self.log.clear()
            self.simulate(mode, self.call, lambda *args:samples.append(args))
            self.assertEqual(samples[:2], [("boot",1), ("boot",11)])
            self.assertEqual(len(samples), 43 if mode=="A2" else 2)
            counts = [row["count"] for name,row in self.log if name=="step"]
            if mode.startswith("A"):
                self.assertEqual(counts[:11],[1]*11)
            else:
                self.assertEqual(counts,[1,10])
            for i,(name,_) in enumerate(self.log):
                if name in ("step","tap"):
                    self.assertEqual((self.log[i-1][0], self.log[i+1][0]), ("status","status"))
        self.assertEqual(counts[-13:], [1]*12+[30])
        self.assertEqual(counts[-18:-13], [600,0,-1,10**9,1])
        self.assertIn(("menu",125),samples)
        self.assertIn(("scene",300),samples)

    def test_wrong_count(self):
        """Refuse a success response that understates the number completed."""
        def corrupt(name, args, **kw):
            """Alter one transport field."""
            reply = self.call(name,args,**kw)
            if name=="step":
                reply["completed"] = 0
            return reply
        with self.assertRaisesRegex(ValueError, "step mismatch"):
            self.simulate("B1", corrupt, Mock())

    def test_wrong_error(self):
        """Do not credit arbitrary transport errors as successful negative controls."""
        for n in c.INVALID:
            with self.assertRaises(ValueError):
                c.invalid(n, {"error":{"code":"bad_params","message":"no connection"}})

    def test_drift(self):
        """Fail on the second observation of F12 if only the video digest changes."""
        serial = iter(range(4))
        def sweep(call, owner, folder, phase, index, frame, verify):
            """Give two F12 observations identical RAM and different backing hashes."""
            record = dict(before=frame,sha256=str(frame),first=dict(guest_time=frame))
            for name in c.filenames(phase):
                c.v.write(folder/name, record)
            return dict(videoSha256=str(next(serial)))
        with tempfile.TemporaryDirectory(dir=os.environ["HELWORKS_SWEET_TEMP"]) as temp:
            folder = Path(temp)
            (folder/"vm-video").mkdir()
            recorder = Mock()
            recorder.mark.side_effect = range(8)
            with patch.object(c,"sweep",sweep), self.assertRaisesRegex(ValueError, "guest changed"):
                c.collect(self.call, OWNER, folder, SHA, self.wait, lambda:self.clock, recorder, "A2")
            self.assertFalse((folder/"hashes.json").exists())

    def test_archive(self):
        """Each reused R6 wire name must become a distinct file covered by the branch seal."""
        def sweep(call, owner, folder, phase, index, frame, verify):
            """Use tiny synthetic bytes to test archival without a VM or launcher."""
            record = dict(before=frame,sha256=str(frame),first=dict(guest_time=frame))
            for name in c.filenames(phase):
                c.v.write(folder/name, record)
            return dict(videoSha256=str(frame))
        with tempfile.TemporaryDirectory(dir=os.environ["HELWORKS_SWEET_TEMP"]) as temp:
            folder = Path(temp)
            (folder/"vm-video").mkdir()
            recorder = Mock()
            recorder.mark.side_effect = range(86)
            with patch.object(c,"sweep",sweep):
                c.collect(self.call, OWNER, folder, SHA, self.wait, lambda:self.clock, recorder, "A2")
            for name in ("clock.log","guest.tty","runtime.json"):
                c.v.write(folder/name, {})
            c.seal(folder, "A2")
            hashes = c.v.read(folder/"hashes.json")
            self.assertEqual(len(hashes), 136)
            self.assertNotEqual(hashes["s00/vm-video/boot-0.bin"], hashes["s01/vm-video/boot-0.bin"])


if __name__=="__main__":
    unittest.main()
