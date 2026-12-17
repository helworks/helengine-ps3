"""Host-only tests. Set TMPDIR to the private Sweet Storage lease before running."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SECTOR = 2048
LIMIT = 50_000_000_000 // SECTOR * SECTOR


def sparse_marker(path, offset):
    """Require sparse support on Windows before creating a large logical extent."""
    with path.open("xb") as stream:
        if os.name == "nt":
            import ctypes
            import msvcrt
            handle = ctypes.c_void_p(msvcrt.get_osfhandle(stream.fileno()))
            if not ctypes.windll.kernel32.DeviceIoControl(
                    handle, 0x900C4, None, 0, None, 0, ctypes.byref(ctypes.c_ulong()), None):
                raise ctypes.WinError()
        stream.seek(offset)
        stream.write(b"X")


class TestMedia(unittest.TestCase):
    def setUp(self):
        lease = Path(os.environ["TMPDIR"]).resolve(strict=True)
        self.exe = lease / ("stream.exe" if os.name == "nt" else "stream")
        directory = tempfile.TemporaryDirectory(dir=lease)
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "disc"
        self.root.mkdir()
        self.copy = self.root.parent / "copy"

    def probe(self, settings, *args, error=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("HELWORKS_")}
        env.update({"HELWORKS_" + k: str(v) for k, v in settings.items()})
        result = subprocess.run([self.exe, *args], env=env, capture_output=True, text=True, timeout=30)
        if error:
            self.assertEqual(result.returncode, 64)
            self.assertEqual(result.stderr, "HELWORKS_IO_ERROR HELWORKS_" + error + "\n")
            self.assertEqual(result.stdout, "")
            return
        result.check_returncode()
        self.assertTrue(result.stderr.startswith("HELWORKS_IO "))
        start = json.loads(result.stderr.removeprefix("HELWORKS_IO "))
        if not args:
            return start
        live = json.loads(result.stdout)
        self.assertEqual(live["media"], start["media"])
        return live

    def test_invalid(self):
        self.assertNotIn("media", self.probe({}))
        self.probe(dict(BD_ROOT=self.root), error="BD_CAPACITY")
        self.probe(dict(BD_CAPACITY=1), error="BD_ROOT")
        for factor in ("0", "01", "17", "-1", "1.0", "1 ", "99999999999999"):
            self.probe(dict(BD_CAPACITY=factor, BD_ROOT=self.root), error="BD_CAPACITY")
        for root in (".", self.root, self.root / "missing", self.exe):
            self.probe(dict(BD_CAPACITY=1, BD_ROOT=root), error="BD_ROOT")
        if os.name != "nt":
            (self.root / "link").symlink_to(self.exe)
            self.probe(dict(BD_CAPACITY=1, BD_ROOT=self.root), error="BD_ROOT")

    def test_boundary(self):
        file = self.root / "stream"
        sparse_marker(file, LIMIT - 1)
        settings = dict(BD_ROOT=self.root, BD_CAPACITY=1)
        self.assertEqual(self.probe(settings)["media"]["allocated_bytes"], LIMIT)
        with file.open("ab") as out:
            out.write(b"Y")
        self.probe(settings, error="BD_CAPACITY")
        live = self.probe(dict(settings, BD_CAPACITY=2), file, self.copy, "last")
        self.assertEqual(self.copy.read_bytes(), b"Y")
        self.assertEqual(live["bytes_seek_count"], dict(bd_read=1, bd_seek=1, hdd_read=1, hdd_write=1))
        self.assertEqual(live["media"]["allocated_bytes"], LIMIT + SECTOR)
        self.assertEqual(live["mode"], "bypass")

    def test_rounding(self):
        sparse_marker(self.root / "first", LIMIT - SECTOR)
        (self.root / "second").write_bytes(b"X")
        self.probe(dict(BD_ROOT=self.root, BD_CAPACITY=1), error="BD_CAPACITY")
        media = self.probe(dict(BD_ROOT=self.root, BD_CAPACITY=16))["media"]
        self.assertEqual(media["limit_bytes"], 800_000_000_000)
        self.assertEqual(media["allocated_bytes"], LIMIT + SECTOR)

    @unittest.skipUnless(os.environ.get("HELWORKS_TEST_CONTENT"), "supply a real PS3 tree")
    def test_package(self):
        root = Path(os.environ["HELWORKS_TEST_CONTENT"]).resolve(strict=True)
        files = {p: p.stat().st_size for p in root.rglob("*") if p.is_file()}
        source = max(files, key=files.get)
        live = self.probe(dict(BD_ROOT=root, BD_CAPACITY=1, BD_READ=16, BD_SEEK=2,
                               HDD_READ=4, HDD_WRITE=8), source, self.copy, "all")
        self.assertEqual(live["media"], dict(bd_capacity=1, files=len(files), limit_bytes=LIMIT,
            logical_bytes=sum(files.values()),
            allocated_bytes=sum(-(-size // SECTOR) * SECTOR for size in files.values())))
        n = files[source]
        self.assertEqual(live["bytes_seek_count"], dict(bd_read=n, bd_seek=0, hdd_read=n, hdd_write=n))
        self.assertEqual(live["mode"], "paced")
        with source.open("rb") as original, self.copy.open("rb") as copy:
            while block := original.read(262144):
                self.assertEqual(copy.read(len(block)), block)
            self.assertEqual(copy.read(1), b"")
        print(json.dumps(live))
