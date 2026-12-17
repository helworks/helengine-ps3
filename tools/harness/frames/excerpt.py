"""/// Silent, uncut PS3 Cube Test excerpt with the master's original presentation spacing."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from evidence import check, digest
from clips import inspect

PROFILES = [('clip.mp4','hevc','hvc1'), ('clip-h264.mp4','h264','avc1')]


def window(video,events):
    """/// Select only the final twelve single steps and the 30-frame step."""
    steps = [e for e in events if e['type']=='step'][-13:]
    check([e['frames'] for e in steps]==[1]*12+[30],'wrong step montage')
    pts = video['packets']
    a = next(i for i,t in enumerate(pts) if t/1e9>=steps[0]['t']-.9)
    b = next(i for i,t in enumerate(pts) if t/1e9>=steps[-1]['tEnd']+.85)
    check(8<(pts[b]-pts[a])/1e9<60,'unexpected public excerpt length')
    return a,b


def clips(bundle,video,events,review):
    """/// Re-encode to the byte cap during build and compare with fresh transcodes during review."""
    lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
    check(lease.resolve(strict=True)==lease and lease.parent in [Path('C:/sweet-temp'),Path('/mnt/c/sweet-temp')],
          'Sweet Storage path required')
    a,b = window(video,events)
    pts = video['packets']
    expected = [t-pts[a] for t in pts[a:b]]
    result = []
    with TemporaryDirectory(dir=lease) as folder:
        for name,codec,tag in PROFILES:
            params = ['-c:v','libx265','-x265-params','pools=none:frame-threads=2:log-level=error'] if codec=='hevc' else ['-c:v','libx264']
            for crf in (20,24,28,32,36):
                trial = Path(folder)/f'{crf}-{name}'
                subprocess.run(['ffmpeg','-nostdin','-n','-v','error','-xerror','-threads','2','-i',video['master'],
                    '-vf',f'trim=start_frame={a}:end_frame={b},setpts=PTS-STARTPTS','-an','-sn','-dn',*params,
                    '-threads:v','4','-preset','fast','-crf',str(crf),'-pix_fmt','yuv420p','-tag:v',tag,
                    '-fps_mode','passthrough','-enc_time_base','1:1000','-video_track_timescale','1000',
                    '-movflags','+faststart','-map_metadata','-1',trial],check=True)
                if trial.stat().st_size<=2_000_000:
                    break
            else:
                raise ValueError('oversized public video')
            path = bundle/name
            if not review:
                with path.open('xb') as out:
                    out.write(trial.read_bytes())
            check(digest(path)==digest(trial),'clip differs from reviewed master')
            result.append(inspect(path,codec,tag,expected))
    return result,dict(startS=pts[a]/1e9,endS=pts[b]/1e9)
