"""Run against a staged pair and a private Sweet Storage lease."""
from pathlib import Path
import shutil
import tempfile
import unittest

from gameplay import Compiler, MODULE, PAIR, check_reference, lease


class GameplayTest(unittest.TestCase):
    def test_edits_and_recovery(self):
        with tempfile.TemporaryDirectory(dir=lease()) as root, Compiler() as compiler:
            edit = Path(root)/'Harness'
            shutil.copytree(PAIR/'A'/MODULE, edit)
            component = edit/'HarnessSceneComponent.cs'
            original = component.read_bytes()
            component.write_bytes(original.replace(b'CodeGain = 3u;', b'CodeGain = 7u;'))
            emitted = compiler.build(0, edit)
            self.assertIn(b'CodeGain = 7U;', (emitted/'HarnessSceneComponent.hpp').read_bytes())
            state = edit/'HarnessState.cs'
            baseline = state.read_bytes()
            state.write_bytes(baseline.replace(b'2166136261u;', b'2166136262u;'))
            with self.assertRaisesRegex(ValueError, 'changed interface'):
                compiler.build(1, edit)
            state.write_bytes(baseline)
            component.write_bytes(original.replace(b'CodeGain = 3u;', b'CodeGain = 5u;'))
            check_reference(compiler.build(2, edit), 'B')
            component.write_bytes(original.replace(b'Tick * CodeGain', b'Tick + CodeGain'))
            edited = compiler.build(3, edit)
            self.assertNotEqual((edited/'HarnessSceneComponent.cpp').read_bytes(),
                                (PAIR/'A/generated-core/HarnessSceneComponent.cpp').read_bytes())
            check_reference(compiler.build(4, PAIR/'A'/MODULE), 'A')


if __name__ == '__main__':
    unittest.main()
