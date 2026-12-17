"""Rebuild the reviewed recipes in memory without SSH or a running guest."""
from hashlib import sha256
import json
from pathlib import Path
import unittest

import apply_elapsed
import build_elapsed
import run_elapsed


class Recipes(unittest.TestCase):
    def test_reproduce(self):
        record = json.loads(Path(__file__).with_name('elapsed-run.json').read_bytes())
        result = record['result']
        self.assertFalse(result['qualification'])
        self.assertEqual(result['build'], 'ps3vm-'+record['patch'][:12]+'@rpcs3-2d103407f871')
        receipt = dict(build=result['build'], sha256=result['executable'])
        raw = json.dumps(receipt, separators=(',', ':'))+'\n'
        self.assertEqual(sha256(raw.encode()).hexdigest(), record['buildReceipt'])
        self.assertEqual(build_elapsed.build()[0], record['recipe'])
        run = run_elapsed.package(result['executable'], record['buildReceipt'])
        self.assertEqual(run[0], record['probeRecipe'])

    def test_mismatch(self):
        with self.assertRaisesRegex(ValueError, 'R7 adapter'):
            apply_elapsed.patch(b'changed')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            run_elapsed.package('a'*64, 'wrong')
