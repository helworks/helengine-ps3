"""/// Offline PS3 policy fixtures. No launcher, display access or capture."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from phase_log import NS, Timeline, timing
import publish
import verify_run as verify


def command(name,t,phase=None):
    """/// Make one normalized acknowledged transport operation on the test clock."""
    return dict(name=name,phase=phase,begin=round(t*NS),end=round((t+.01)*NS),frame=round(t*10),failed=False)


def sample_data():
    """/// Build disjoint still/motion intervals for the three verified game stages."""
    calls = [command('bootstrap',.1),command('launch',.2),command('status',.22),
             dict(command('step',.25),frame=1,count=1),command('status',.5,'boot')]
    phases = {}
    rgb = list(range(2400))
    for n,name in enumerate(verify.PHASES):
        t = 3+12*n
        for method,delta in [('resume',-.5),('pause',0),('pause',5),('resume',6),('resume',8.6),
                             ('pause',9),('resume',9.4),('pause',10)]:
            calls.append(command(method,t+delta,name))
        rgb[t*60:(t+6)*60] = [n]*360
        phases[name] = dict(samples=[dict(endNs=round((t+d)*NS),elapsedUs=10 if i<7 else 20,
                                           executedPCs=[0x35160,0x215070,0xd2228])
                                     for i,d in enumerate([-.8,.2,1.3,2.4,3.5,4.6,5.1,9.2])])
    calls.append(command('stop',39))
    video = dict(origin=0,wall=0,bound=300000000,pid=42,rgb=rgb,
                 progress='frame=2400\ndup_frames=0\ndrop_frames=0\nprogress=end\n',
                 grabs=[round(n*1e6/60)*1000 for n in range(len(rgb))],
                 packets=[round(n*1000/60)*1000000 for n in range(len(rgb))])
    return dict(calls=calls,phases=phases,runtime=dict(pid=42,display=':97',launchId='synthetic'),
                hashes={},journalRows=100),video


class PauseTests(unittest.TestCase):
    """/// Reject altered capture, timing, phase or launch evidence before publication."""

    def test_rpc_regions(self):
        """/// Reject a shifted, truncated, ambiguous or duplicated memory declaration."""
        main = dict(memory_type='main',size=1<<28)
        vm = dict(memory_type='vm',size=1<<32)
        status = dict(memory_types=['main','vm'],state_groups=['cpu'],memory_regions=[vm,main],
                      cpu_targets=[dict(id='ppu0',default=True,aliases=['cpu','main','ppu'])])
        verify.advertised(status)
        for bad in (main,dict(vm,size=1<<31),dict(vm,address=1),dict(vm,size=float(1<<32))):
            with self.assertRaises(ValueError):
                verify.advertised(dict(status,memory_regions=[main,bad]))

    def test_route(self):
        """/// Replay all 24 simulated VM sweeps and reject a tampered clock-to-video marker."""
        import fixture
        from memory import video
        lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
        self.assertEqual(lease.resolve(strict=True),lease)
        self.assertEqual(lease.parent,Path('C:/sweet-temp'))
        with TemporaryDirectory(dir=lease) as work, patch.dict('sys.modules',video=video), \
                patch.object(video,'COUNT',1),patch.object(video,'STACK',[(128,1),(131,256)]):
            folder = Path(work)
            fixture.create(folder)
            policy = dict(verify.criteria(),platform='ps3',feature='pause',pins=fixture.PINS)
            report = verify.review(folder,policy)
            self.assertEqual(sum(len(p['samples']) for p in report['phases'].values()),24)
            backing = folder/'vm-video/menu-5.bin'
            backing.write_bytes(bytes(4095))
            with self.assertRaisesRegex(ValueError,'changed vm-video'):
                verify.review(folder,policy)
            backing.write_bytes(bytes(4096))
            marks = folder/'marks.json'
            marks.write_bytes(b'[]')
            with self.assertRaisesRegex(ValueError,'changed marks'):
                verify.review(folder,policy)

    def test_criteria(self):
        """/// Confirm 48 successful proofs on a complete synthetic timeline."""
        report,video = sample_data()
        self.assertTrue(all(timing(video,report).values()))
        events = Timeline(video).build(report)
        self.assertEqual(len({e['checkId'] for e in events if e['type']=='check'}),48)
        report['phases']['menu']['samples'][5]['executedPCs'] = [verify.p.SLEEP]
        with self.assertRaisesRegex(ValueError,'executed PC'):
            Timeline(video).build(report)

    def test_bad_windows(self):
        """/// One changed grab, a static resume, and an unrelated X11 owner must all fail."""
        report,video = sample_data()
        video['rgb'][300] = 999
        with self.assertRaisesRegex(ValueError,'paused image'):
            Timeline(video).build(report)
        video['rgb'][300] = 0
        video['rgb'][540:696] = [1]*156
        with self.assertRaisesRegex(ValueError,'running progress'):
            Timeline(video).build(report)
        video['pid'] = 1
        with self.assertRaisesRegex(ValueError,'surface'):
            timing(video,report)

    def test_bad_times(self):
        """/// Refuse a missed slot and a corrupt master even with exact picture repetition."""
        report,video = sample_data()
        video['grabs'][500] += 9000000
        with self.assertRaisesRegex(ValueError,'capture timing'):
            timing(video,report)

    def test_bundle(self):
        """/// Exercise real silent FFmpeg transcodes, ffprobe, the site projection and re-review."""
        lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
        self.assertEqual(lease.resolve(strict=True),lease)
        self.assertEqual(lease.parent,Path('C:/sweet-temp'))
        with TemporaryDirectory(dir=lease) as work:
            folder = Path(work)/'run'
            folder.mkdir()
            output = Path(work)/'public'
            report,video = sample_data()
            master = folder/'master.mkv'
            subprocess.run(['ffmpeg','-v','error','-nostdin','-n','-f','lavfi','-i','testsrc=s=80x45:r=60:d=40',
                            '-vf','scale=1280:720:flags=neighbor','-c:v','libx264rgb','-threads','2',
                            '-preset','ultrafast','-qp','0','-an',master],check=True)
            report['hashes']['master.mkv'] = verify.digest(master)
            video['master'] = master
            policy = Path(work)/'policy.json'
            pins = dict(emulatorSha256='a'*64,contentSha256='b'*64)
            policy.write_bytes(verify.encode(dict(verify.criteria(),platform='ps3',feature='pause',pins=pins)))
            (folder/'capture.json').write_text('{"display":":97"}')
            with patch.object(publish,'POLICY',policy),patch.object(publish,'review',return_value=report), \
                    patch.object(publish,'inspect_master',return_value=video):
                pin = verify.digest(policy)
                result = publish.export(folder,output,pin,False)
                self.assertEqual(result['checks'],48)
                self.assertEqual(result,publish.export(folder,output,pin,True))
                self.assertEqual(len(list(output.iterdir())),5)
                self.assertNotIn('runtime.json',(output/'manifest.json').read_text(encoding='utf8'))


if __name__ == '__main__':
    unittest.main()
