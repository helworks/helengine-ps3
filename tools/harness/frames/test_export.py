"""/// Offline projection, capture rule and transcoding tests with a synthetic master."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import proof
from evidence import BRANCHES,PHASES,COUNTS,p,digest
from phase_log import NS
from test_frames import lease


def command(name,t,**fields):
    """/// Construct an observed request and a response on a single monotonic clock."""
    return dict(name=name,begin=round(t*NS),end=round((t+.01)*NS),failed=False,**fields)


def simulated():
    """/// Keep fake video separated from the real transport audit by an explicit test double."""
    reports,owners = {},[]
    for i,mode in enumerate(BRANCHES):
        t = 1+2*i
        calls = [command(n,t+j*.1) for j,n in enumerate(('bootstrap','launch','status','status','step','status','status'))]
        calls[4].update(before=0,frame=1,count=1)
        owners.append(dict(owner=dict(pid=42+i),bound=round((t+.55)*NS)))
        runtime = dict(pid=42+i,display=':97',launchId='launch-test-'+mode)
        reports[mode] = dict(calls=calls,runtime=runtime)
        if mode!='A2':
            calls.append(command('stop',t+1))
    samples,phases = [],{}
    for n,phase in enumerate(PHASES):
        t = 8+n*2
        entry,recovery = [dict(endNs=(t+j)*NS,elapsedUs=10+j,phase=phase,
                               executedPCs=[0x35160,0x215070,p.SPIN+32]) for j in range(2)]
        samples.extend([entry,recovery])
        blocks = {str(k):dict(observations=[entry]) for k in COUNTS}
        phases[phase] = dict(entry=entry,blocks=blocks,recovery=[recovery])
    reports['A2'].update(samples=samples,phases=phases)
    calls.append(command('tap',10.3))
    long = command('step',13,frame=973,before=373,count=600)
    long['end'] = 15*NS
    calls.append(long)
    phases['scene']['blocks']['600'] = dict(call=long,observations=[recovery])
    phases['scene']['recovery'] = [dict(recovery,endNs=16*NS)]
    rgb = [0]*1560
    rgb[780:900] = range(120)
    for i,count in enumerate([1]*12+[30]):
        t = 17+.56*i
        calls.append(command('step',t,before=980+i,frame=980+i+count,count=count,role='clip'))
        start = round((t+.05)*60)
        rgb[start:] = [i+1]*(len(rgb)-start)
    samples.append(dict(recovery,endNs=25*NS))
    calls.append(command('stop',25.5))
    return reports,dict(wall=1800000000000000000,origin=0,owners=owners,rgb=rgb,cadence=dict(backend='xshm'),
                        progress='frame=1560\ndup_frames=0\ndrop_frames=0\nprogress=end\n',
                        grabs=[round(n*1e6/60)*1000 for n in range(len(rgb))],
                        packets=[round(n*1000/60)*1000000 for n in range(len(rgb))])


class ExportTests(unittest.TestCase):
    """/// Exercise the wiki validator and exact packet review without touching a live run."""

    def test_disturbance(self):
        """/// Reject a one-grab glitch between commands and a late sample during JIT warmup."""
        reports,video = simulated()
        proof.timing(video,reports)
        proof.pictures(video,reports['A2'])
        video['rgb'][1040] = 999
        with self.assertRaisesRegex(ValueError,'unstable'):
            proof.pictures(video,reports['A2'])
        video['grabs'][85] += 9000000
        with self.assertRaisesRegex(ValueError,'timing'):
            proof.timing(video,reports)

    def test_bundle(self):
        """/// Run Node and both video codecs against an explicitly simulated input report."""
        with TemporaryDirectory(dir=lease()) as temp:
            folder = Path(temp)/'run'
            folder.mkdir()
            public = Path(temp)/'public'
            reports,video = simulated()
            video['master'] = folder/'master.mkv'
            (folder/'capture.json').write_text('{"display":":97"}')
            subprocess.run(['ffmpeg','-v','error','-nostdin','-n','-f','lavfi','-i','testsrc=s=80x45:r=60:d=26',
                            '-vf','scale=1280:720:flags=neighbor','-c:v','libx264rgb','-threads','2',
                            '-preset','ultrafast','-qp','0','-an',video['master']],check=True)
            with patch.object(proof,'review',return_value=reports),patch.object(proof,'inspect_master',return_value=video):
                pin = digest(proof.POLICY)
                result = proof.export(folder,public,pin,False)
                self.assertEqual(result['checks'],40)
                self.assertEqual(result,proof.export(folder,public,pin,True))
                self.assertEqual(len(list(public.iterdir())),5)


if __name__=='__main__':
    unittest.main()
