"""PS3 one-launch capture, plus an offline packet and pixel verifier."""
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import time

if __package__:
    from . import surface
else:
    import surface
from time import monotonic_ns
check = surface.check
FILES = ('master.mkv','capture.log','capture-progress.txt')


def digest(path):
    """/// Stream the entire master rather than buffering it in memory."""
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):
            h.update(block)
    return h.hexdigest()


def sync():
    """/// Bound clock projection error by bracketing a real-time sample."""
    a = monotonic_ns()
    wall = time.time_ns()
    b = monotonic_ns()
    check(b-a<1000000,'clock uncertainty')
    return [(a+b)//2,wall,b-a]


def command(folder,display):
    """/// Preserve each x11grab PTS including startup and shutdown."""
    return ['ffmpeg','-hide_banner','-nostats','-loglevel','info','-n','-f','x11grab',
            '-draw_mouse','0','-framerate','60','-video_size','1280x720',
            '-use_wallclock_as_timestamps','1','-i',display,'-copyts','-vf',
            'settb=1/1000000,showinfo=checksum=0','-fps_mode','passthrough',
            '-enc_time_base','1:1000','-c:v','libx264rgb','-qp','0','-preset','ultrafast',
            '-threads','2','-flush_packets','1','-cluster_time_limit','1000',
            '-progress',str(folder/FILES[2]),'-stats_period','0.5',str(folder/FILES[0])]


def stamps(text):
    """/// Use integer microseconds, avoiding rounded pts_time diagnostics."""
    rows = re.findall(r'Parsed_showinfo_\d+ @ [^\]]+\]\s+n:\s*(\d+)\s+pts:\s*(-?\d+)',text)
    check(rows and 'config in time_base: 1/1000000' in text,'missing capture timestamps')
    check(all(int(n)==i for i,(n,t) in enumerate(rows)),'missing grabs')
    return [int(t)*1000 for n,t in rows]


class Recorder:
    """/// Own one FFmpeg process and its private display witness for one RPCS3 launch."""

    def __init__(self, out, sessions=1):
        """/// Use the existing private run folder and never replace prior capture files."""
        self.out = Path(out)
        check(sessions in (1,4),'session count')
        self.sessions = sessions
        self.owners = []
        self.process = None

    def __enter__(self):
        """/// Verify isolation before any frame, and wait for an actual grab before bootstrap."""
        check(not any((self.out/n).exists() for n in (*FILES,'capture.json')),'existing recording')
        self.display,self.server = surface.private()
        check(not surface.windows(self.display),'display not empty')
        self.start = sync()
        log = self.out/FILES[1]
        with log.open('xb') as stream:
            self.process = sp.Popen(command(self.out,self.display),stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=stream)
        try:
            deadline = monotonic_ns()+10**10
            while not re.search(rb'\]\s+n:\s*0\s+pts:',log.read_bytes()):
                check(monotonic_ns()<deadline and self.process.poll() is None,'capture startup')
                time.sleep(.01)
            return self
        except BaseException:
            self.finish()
            raise

    def bind(self,pid):
        """/// Tie the first launched game surface to its reported emulator PID."""
        check(len(self.owners)<self.sessions and
              all(row['owner']['pid']!=pid for row in self.owners),'unexpected launch')
        owner = surface.bind(self.display,pid)
        self.owners.append(dict(owner=owner,bound=self.mark()))
        return self.owners[-1]['bound']

    def mark(self):
        """/// Timestamp a journal boundary without requesting a new presentation."""
        check(self.process.poll() is None,'recorder exited')
        return monotonic_ns()

    def finish(self):
        """/// Request a muxer flush via stdin and reap even a stalled encoder."""
        try:
            self.process.communicate(input=b'q',timeout=20)
        except sp.TimeoutExpired:
            self.process.kill()
            self.process.wait()
            raise

    def __exit__(self,kind,exc,tb):
        """/// Publish a receipt only for a complete process lifetime and admitted owner."""
        self.finish()
        if kind is not None:
            return
        end = sync()
        check(self.process.returncode==0 and len(self.owners)==self.sessions,'unbound or failed recording')
        doc = dict(display=self.display,server=self.server,start=self.start,end=end,
                   rc=self.process.returncode,files={n:digest(self.out/n) for n in FILES})
        doc.update(self.owners[0] if self.sessions==1 else dict(owners=self.owners))
        with (self.out/'capture.json').open('x') as f:
            json.dump(doc,f,sort_keys=True)


def media(path):
    """/// Independently count video packets and hash every decoded RGB24 image in display order."""
    data = json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-show_packets',
                                     '-show_entries','packet=pts:stream=index,codec_name,width,height,pix_fmt,time_base',
                                     '-of','json',str(path)]))
    s, = data['streams']
    check([s[k] for k in ('codec_name','width','height','pix_fmt','time_base')]==
          ['h264',1280,720,'gbrp','1/1000'],'unexpected master stream')
    pts = [int(p['pts'])*1000000 for p in data['packets']]
    hashes = sp.check_output(['ffmpeg','-v','error','-xerror','-nostdin','-threads','2',
                              '-i',str(path),'-pix_fmt','rgb24','-fps_mode','passthrough',
                              '-f','framehash','-hash','sha256','-'],text=True)
    rgb = [line.split(',')[-1].strip() for line in hashes.splitlines() if line and not line.startswith('#')]
    check(len(rgb)==len(pts) and all(re.fullmatch('[0-9a-f]{64}',v) for v in rgb),'decoder count')
    return pts,rgb


def bindings(doc,sessions,origin,last):
    """Verify unique ordered guest owners for the requested route."""
    check(sessions in (1,4) and ('owners' in doc)==(sessions==4),'session count')
    rows = doc['owners'] if sessions==4 else [dict(owner=doc['owner'],bound=doc['bound'])]
    check(len(rows)==sessions,'missing launch')
    seen = set()
    for row in rows:
        owner = row['owner']
        check(owner['geometry']==[0,0,1280,720,0,24] and owner['window']>0 and owner['pid']>0,
              'wrong surface')
        check(owner['pid'] not in seen and origin<=row['bound']<=last,'invalid capture binding')
        seen.add(owner['pid'])
        origin = row['bound']+1
    return dict(owners=rows) if sessions==4 else dict(pid=owner['pid'],**rows[0])


def inspect_master(out,sessions=1):
    """/// Return relative nanoseconds for rule B. The caller must audit journal steady boundaries."""
    out = Path(out)
    doc = json.loads((out/'capture.json').read_bytes())
    check(doc['rc']==0 and doc['files']=={n:digest(out/n) for n in FILES},'capture receipt')
    a,b = doc['start'],doc['end']
    check(all(0<=s[2]<1000000 for s in (a,b)) and abs((a[1]-a[0])-(b[1]-b[0]))<2000000,
          'clock drift')
    g = stamps((out/FILES[1]).read_text(errors='replace'))
    wall = g[0]
    origin = wall-a[1]+a[0]
    check(a[1]<=wall<=g[-1]<=b[1],'capture outside recording')
    identity = bindings(doc,sessions,origin,origin+g[-1]-wall)
    progress = (out/FILES[2]).read_text()
    counters = dict(line.split('=',1) for line in progress.splitlines() if '=' in line)
    check([counters.get(k) for k in ('progress','frame','dup_frames','drop_frames')]==
          ['end',str(len(g)),'0','0'],'encoder counters')
    master = out/FILES[0]
    p,rgb = media(master)
    check(len(g)==len(p) and all(abs(x-y)<=1000000 for x,y in zip(g,p)),'packet correspondence')
    check(all(x<y for x,y in zip(g,g[1:])) and sorted(p)==p,'nonmonotonic capture')
    d = [t-wall-i*16667000 for i,t in enumerate(g)]
    return dict(master=master,**identity,origin=origin,
                wall=wall,progress=progress,grabs=[t-wall for t in g],packets=[t-wall for t in p],
                rgb=rgb,cadence=dict(count=len(g),maxLatenessNs=max(d)-min(d)))
