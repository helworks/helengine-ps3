"""Measure private RPCS3 tuning only inside the isolated Linux container."""
import json
import os
from pathlib import Path
import re
import secrets
import sys
from time import monotonic_ns

from review import review

sys.path.insert(0, '/runtime')
import session
from identity import attest, require, sha
from pause_collect import navigate, state

OUT = session.OUT
BASE = [80,0,60,0,0]
KEYS = ('CPU_READ_TICKS','RSX_METHOD_TICKS','FLIP_HZ','RAM_CUT_MIB','VRAM_CUT_MIB')
MEDIA = ('BD_READ','BD_SEEK','HDD_READ','HDD_WRITE','BD_CAPACITY')
VARIANTS = {'base':BASE, 'read':[160,0,60,0,0], 'fifo':[80,80,60,0,0], 'flip':[80,0,90,0,0],
            'ram':[80,0,60,16,0], 'vram':[80,0,60,0,16]}


def profile(name):
    """Select a single cost, a memory budget or the explicitly combined stress profile."""
    factors = dict.fromkeys(MEDIA,1)
    mode = 'paced'
    if name in ('combined','combined-lv2'):
        settings = [160,80,90,16,16 if name=='combined' else 0]
        factors.update(dict.fromkeys(MEDIA,4),BD_CAPACITY=2)
    elif name in VARIANTS:
        settings = VARIANTS[name]
    else:
        settings = BASE
        if name == 'bypass':
            mode = 'bypass'
        else:
            key = name.upper().replace('-','_')
            require(key in factors,'unknown profile')
            factors[key] = 2 if key=='BD_CAPACITY' else 4
    env = session.environment()
    env.update({'HELWORKS_'+key:str(value) for key,value in zip(KEYS,settings,strict=True)})
    env.update({'HELWORKS_'+key:str(value) for key,value in factors.items()})
    env.update(HELWORKS_RSX_TRACE=str(OUT/'rsx.log'),HELWORKS_IO_MODE=mode,
               HELWORKS_IO_RUN_ID=secrets.token_hex(16),HELWORKS_BD_ROOT=str(session.GAME.parent))
    return env,settings


def measure(client,build,digest,settings,env):
    """Execute only the two-confirmation menu route and sample internal counters while frozen."""
    call = session.transport(client, OUT)
    start = monotonic_ns()
    call('bootstrap',{})
    launch = call('launch',dict(system='ps3',name='ps3_session',content_path=str(session.GAME),start_frozen=True))
    lid = launch['launch_id']
    try:
        info = attest(launch,client.proc.pid,build,digest,os.environ['DISPLAY'],start)
        owner = (lid,info['pid'],build)
        frame = 0
        points = []
        for phase,target in [('entry',0),('first',1),('menu',125),('scene',260)]:
            if target:
                navigate(call,owner,phase,frame,target)
            st = call('status',{})
            require(state(st,owner)==(target,'frozen'),'wrong guest stop')
            if not target:
                require(st['boundary']=='pre_first_instruction' and st['guest_time']['ticks80MHz']==0,'entry')
            points.append(dict(frame=target,ticks=st['guest_time']['ticks80MHz'],io=st.get('helworks_io')))
            frame = target
        data = review(OUT/'rsx.log',settings,frame,OUT/'clock.log')
        for mark in points[1:]:
            require(mark['ticks']==data['frames'][mark['frame']-1]['after'],'status clock mismatch')
        session.write(OUT/'trace.json',data)
        io = points[-1]['io']
        require(io and io['run_id']==env['HELWORKS_IO_RUN_ID'] and io['mode']==env['HELWORKS_IO_MODE']
                and io['media']['bd_capacity']==int(env['HELWORKS_BD_CAPACITY'])
                and all(io['requested'][key.lower()]==int(env['HELWORKS_'+key]) for key in MEDIA[:-1]),
                'media profile')
    finally:
        ack = call('stop',dict(launch_id=lid))
        require(ack['stopped'] is True and ack['launch_id']==lid and ack['processes']['completed'] is True,'stop')
    return dict(info,qualification=False,tuningOnly=True,points=points,stopped=True,
                methods=sum(data['registerCounts'].values()),draws=sum(f['draws'] for f in data['frames']),
                cpuReads=data['reads'],profile=data['profile'],traceSha256=data['sha256'],
                clockSha256=data['timeTraceSha256'],routeSha256=sha(OUT/'route.jsonl'))


def run():
    """Allow only the pinned isolated host, stock MCP and read-only menu assets."""
    require(Path('/.dockerenv').is_file() and os.getuid()!=0 and os.nice(0)==19
            and os.sched_getaffinity(0)=={6,7}
            and {n.name for n in Path('/sys/class/net').iterdir()}=={'lo'}
            and re.fullmatch(':[0-9]+',os.environ['DISPLAY']) and not Path('/dev/snd').exists()
            and not any(k in os.environ for k in ('WAYLAND_DISPLAY','PULSE_SERVER','XAUTHORITY')),
            'container isolation')
    digest = os.environ['PS3_PROBE_SHA256']
    receipt = json.loads(Path('/build.json').read_bytes())
    require(receipt['sha256']==digest and re.fullmatch('ps3tune-[a-f0-9]{12}@rpcs3-2d103407f871',receipt['build']),
            'tuning build')
    session.references()
    session.validate(digest)
    env, settings = profile(os.environ['PS3_TUNING'])
    client = session.Mcp(str(session.SERVER),env,str(OUT/'diag'))
    try:
        summary = measure(client,receipt['build'],digest,settings,env)
    finally:
        client.close()
        session.validate(digest)
    session.write(OUT/'summary.json',summary)


if __name__=='__main__':
    run()
