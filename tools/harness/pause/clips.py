"""/// Silent, uncut PS3 Cube Test excerpt with the master's original presentation spacing."""
from fractions import Fraction
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from verify_run import check, digest

PROFILES = [('clip.mp4','hevc','hvc1'), ('clip-h264.mp4','h264','avc1')]


def window(video,events):
    """/// Select complete packets around the last scored resume without crossing a pending command."""
    resume = [e for e in events if e['type']=='resume'][-3]
    pts = video['packets']
    free = [i for i,t in enumerate(pts) if not any(e['type']!='state' and e['t']<t/1e9<e.get('tEnd',e['t'])
                                                   for e in events)]
    moving, = [e for e in events if e.get('checkId')=='scene.visual_running_after_resume']
    target = max(resume['tEnd']+4.5,moving['t']+.1)
    b = next((i for i in free if pts[i]/1e9>=target),free[-1])
    check(pts[b]/1e9>moving['t'],'missing public motion')
    start = min(resume['t']-4,pts[b]/1e9-8.5)
    a = max(i for i in free if pts[i]/1e9<=start)
    check(8<(pts[b]-pts[a])/1e9<60,'unexpected public excerpt length')
    return a,b


def inspect(path,codec,tag,expected):
    """/// Demand the selected video stream alone and an exact millisecond-by-millisecond PTS match."""
    probe = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'stream=codec_name,codec_tag_string,pix_fmt,width,height,avg_frame_rate,time_base,duration:frame=pts',
        '-of','json',path]))
    stream, = probe['streams']
    check([stream[k] for k in ('codec_name','codec_tag_string','pix_fmt','width','height','time_base')]
          ==[codec,tag,'yuv420p',1280,720,'1/1000'],'unexpected public stream')
    check([f['pts']*1000000 for f in probe['frames']]==expected,'missing, retimed or extra pictures')
    return dict(path=path.name,sha256=digest(path),durationS=float(stream['duration']),
                fps=float(Fraction(stream['avg_frame_rate'])))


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
