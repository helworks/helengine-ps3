"""Black-box tests against the private host-only timing probe."""
import json
import os
from pathlib import Path
import subprocess
import unittest

FACTORS = dict(HELWORKS_BD_READ="4", HELWORKS_BD_SEEK="2", HELWORKS_HDD_READ="1",
               HELWORKS_HDD_WRITE="16", HELWORKS_IO_RUN_ID="03bc" * 8)


def exercise(settings, valid=True):
    """Use an isolated process per configuration so first-use caching is exercised."""
    exe = Path(os.environ["HELWORKS_TEST_PROBE"]).resolve(strict=True)
    clean = {k:v for k,v in os.environ.items() if not k.startswith("HELWORKS_")}
    run = subprocess.run([exe], env={**clean, **settings}, text=True, capture_output=True, timeout=4)
    if not valid:
        if run.returncode != 64 or not run.stderr.startswith("HELWORKS_IO_ERROR ") or run.stdout:
            raise AssertionError("malformed configuration was accepted")
        return
    run.check_returncode()
    line, = run.stderr.splitlines()
    if not line.startswith("HELWORKS_IO "):
        raise AssertionError("missing machine-readable startup line")
    status, ns = run.stdout.splitlines()
    return json.loads(line.removeprefix("HELWORKS_IO ")), json.loads(status), list(map(int,ns.split()))


class TestBackend(unittest.TestCase):
    """Check independent scaling, observed waits, correlation, and rejection behavior."""

    def test_profile(self):
        """An explicit seek floor must pause the host even with all real media calls omitted."""
        config, status, values = exercise({**FACTORS, "HELWORKS_BD_SEEK_US":"20000"})
        self.assertEqual(config["platform"], "ps3")
        self.assertEqual(config["run_id"], FACTORS["HELWORKS_IO_RUN_ID"])
        self.assertEqual(config["mode"], "paced")
        self.assertEqual(config["io"], dict(bd_read=4,bd_seek=2,hdd_read=1,hdd_write=16))
        self.assertEqual(values[:4], [250000,10000000,1000000,62500])
        self.assertGreaterEqual(values[4], values[1])
        self.assertEqual(status["bytes_seek_count"], dict(bd_read=9000,bd_seek=1,hdd_read=50000,hdd_write=40000))
        self.assertGreater(status["waited_ns"]["bd_seek"], 0)
        self.assertEqual(status["waited_ns"]["bd_read"], 0)
        self.assertEqual(status["io"], config["io"])

    def test_bypass(self):
        """No factors or an explicit bypass must leave timing unlimited."""
        for settings in ({}, {**FACTORS, "HELWORKS_IO_MODE":"bypass"}):
            cfg, live, values = exercise(settings)
            self.assertEqual(cfg["mode"], "bypass")
            self.assertEqual(list(cfg["io"].values()), [1]*4)
            self.assertEqual(values[:4], [0]*4)
            self.assertFalse(any(live["waited_ns"].values()))
        self.assertEqual(cfg["requested"]["hdd_write"],16)

    def test_references(self):
        """Override each reference and verify ceiling division for non-integral nanoseconds."""
        config, _, values = exercise({**FACTORS, "HELWORKS_IO_MODE":"paced",
            "HELWORKS_BD_SEEK_US":"99", "HELWORKS_BD_READ_BPS":"7000000",
            "HELWORKS_HDD_READ_BPS":"75000000", "HELWORKS_HDD_WRITE_BPS":"50000000"})
        self.assertEqual(values[:4],[321429,49500,666667,50000])
        self.assertEqual(config["base_bps_seek_us"]["bd_seek"],99)

    def test_factor_sweep(self):
        """Check ceiling division for every supported multiplier in each channel."""
        for factor in range(1, 17):
            factors = {key: str(factor) for key in FACTORS if key != "HELWORKS_IO_RUN_ID"}
            cfg, _, values = exercise({**factors, "HELWORKS_BD_SEEK_US": "1000"})
            self.assertEqual(list(cfg["io"].values()), [factor] * 4)
            self.assertEqual(values[:4], [(1_000_000 + factor - 1) // factor] * 4)

    def test_reject(self):
        """Refuse partial profiles, malformed values and unsafe correlation strings."""
        exercise({"HELWORKS_BD_SEEK":"1"},False)
        exercise({"HELWORKS_IO_MODE":"paced"},False)
        for key, values in {
            "HELWORKS_BD_READ": ["", "01", "0", "-1", "17", "2.0", " 1", "200000000000"],
            "HELWORKS_IO_RUN_ID": ["", "g"*32, "a"*31, 'a'*31+'"'],
            "HELWORKS_IO_MODE": ["auto"],
            "HELWORKS_BD_SEEK_US": ["0", "1000001"],
            "HELWORKS_HDD_WRITE_BPS": ["900000", "1000000001"],
        }.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    exercise({**FACTORS, key:value}, False)


if __name__ == "__main__":
    unittest.main()
