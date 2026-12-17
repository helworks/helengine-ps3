"""Synthetic only. Never open an X display or launch a game."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import continuous as c


class CaptureTests(unittest.TestCase):
    """/// Exercise the fail-closed boundary and the real lossless video path."""

    def test_display(self):
        """/// Refuse network forwarding and extra windows before recording."""
        with patch.dict(os.environ,DISPLAY='localhost:10'):
            with self.assertRaises(ValueError):
                c.surface.private()
        with patch.object(c.surface,'windows',return_value=[{}]):
            with patch.object(c.surface,'private',return_value=(':70',44)):
                with self.assertRaisesRegex(ValueError,'not empty'):
                    c.Recorder(Path(os.environ['HELWORKS_SWEET_TEMP'])).__enter__()

    def test_bind(self):
        """/// Refuse a foreign surface or extra client even at the requested resolution."""
        item = dict(window=123,pid=45,geometry=[0,0,1280,720,0,24])
        with patch.object(c.surface,'windows',return_value=[item]):
            self.assertEqual(c.surface.bind(':70',45),item)
            with patch.object(c.surface.time,'monotonic',side_effect=[0,11]):
                with self.assertRaises(ValueError):
                    c.surface.bind(':70',46)

    def test_four_generations(self):
        """Require four distinct processes within one uninterrupted recording."""
        rows = [dict(owner=dict(window=4,pid=i,geometry=[0,0,1280,720,0,24]),bound=10*i)
                for i in range(1,5)]
        doc = dict(owners=rows)
        self.assertEqual(c.bindings(doc,4,0,45),doc)
        for invalid in (rows[:3],rows[::-1],rows+[rows[0]],rows[:3]+[dict(rows[0],bound=40)]):
            with self.assertRaises(ValueError):
                c.bindings(dict(owners=invalid),4,0,45)
        with self.assertRaises(ValueError):
            c.bindings(doc,1,0,45)

    def test_master(self):
        """/// Replace just the input with lavfi and verify the exact production encoder and decoder."""
        base = Path(os.environ['HELWORKS_SWEET_TEMP'])
        with tempfile.TemporaryDirectory(dir=base) as d:
            path = Path(d)
            cmd = c.command(path,':70')
            cmd[cmd.index('-f'):cmd.index('-copyts')] = [
                '-f','lavfi','-i','color=black:s=1280x720:r=60:d=1.1']
            cmd[cmd.index('-vf')+1] = 'settb=1/1000000,setpts=PTS+1800000000000000,showinfo=checksum=0'
            with (path/'capture.log').open('xb') as f:
                subprocess.run(cmd,stderr=f,check=True)
            wall = 1800000000000000000
            receipt = dict(owner=dict(window=123,pid=45,geometry=[0,0,1280,720,0,24]),
                           start=[100,wall,50],end=[2000000100,wall+2000000000,50],bound=500000000,
                           rc=0,files={n:c.digest(path/n) for n in c.FILES})
            doc = path/'capture.json'
            doc.write_text(json.dumps(receipt))
            data = c.inspect_master(path)
            self.assertEqual(data['origin'],100)
            self.assertEqual(data['rgb'],[hashlib.sha256(bytes(1280*720*3)).hexdigest()]*66)
            self.assertEqual(data['grabs'][0],0)
            receipt['end'][1]+=3000000
            doc.write_text(json.dumps(receipt))
            with self.assertRaisesRegex(ValueError,'drift'):
                c.inspect_master(path)
            (path/'capture.log').write_text('changed')
            with self.assertRaisesRegex(ValueError,'receipt'):
                c.inspect_master(path)


if __name__=='__main__':
    unittest.main()
