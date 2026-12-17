"""/// Offline Frames evidence over the original PS3 Demo Disc and the R6 memory capture."""
from hashlib import sha256
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'pause'))
from verify_run import (PHASES, Journal, audit, base, binding, check, criteria as pause_criteria,
                        digest, encode, original, p, same, scope, v)
from memory import video

BRANCHES = ('A1','B1','B2','A2')
COUNTS = (1,2,10,60)
POLICY = HERE/'policy-v1.json'


def criteria():
    """/// Name every check required for one recording with four clean starts."""
    checks = ['launch.pinned_process','launch.first_frame','branches.same_origin','branches.additivity']
    identity = []
    for phase in PHASES:
        ids = {k:f'{phase}.identity.{k}' for k in ('code','pc','counter')}
        identity.append(dict(phase=phase,**ids))
        checks.extend(ids.values())
        checks.extend(f'{phase}.step{n}.exact_and_frozen' for n in COUNTS)
        checks.extend(f'{phase}.'+k for k in ('entry','step_resume_and_running_refusal','coverage_complete'))
    checks.extend(['scene.step600.exact_and_frozen','scene.step600.motion','scene.refusals',
                   'scene.cross_navigation','scene.visible_steps','cleanup.stop'])
    return dict(id='ps3-rpcs3-frames-v1',requiredChecks=checks,identity=identity)


def attestation(folder,pins):
    """/// Reuse the same launcher and emulator identity contract as the PS3 Pause run."""
    runtime = v.read(folder/'runtime.json')
    owner = binding(runtime,v.read(folder/'owner.json'),
                    dict(pause_criteria(),platform='ps3',feature='pause',pins=pins))
    return runtime,owner


def inspect_sample(route,phase):
    """/// Reconstruct one sweep from its RPCs and R6 export before trusting the saved digest."""
    n = len(route.samples)
    path = route.folder/f's{n:02}'
    label = phase+'-0'
    snap,record,_ = original.sweep(route.j,path,phase,0,route.owner,route.frame,route.rows)
    data = v.read(path/(label+'.json'))
    first,last = data['first'],data['last']
    scope.advertised(first)
    scope.advertised(last)
    census = video.verify(path,label,first,last)
    check(census['plannedBytes']==record['vmBytes'] and census['metadataPages']==2**20 and
          census['videoBytes']==4096*census['videoPages']>0 and
          census['videoPages']==census['pages']['videoReadableNotRead'] and
          census['stackGuardPages']==census['pages']['allocatedNoRead'],'coverage')
    info = dict(phase=phase,index=0,frame=route.frame)
    mark,bracket = route.marks[n],route.j.samples[n]
    a,b = mark['startNs'],mark['endNs']
    check(same(mark,dict(info,startNs=a,endNs=b)) and type(a) is type(b) is int and
          bracket['prior']<=a<=bracket['start']<bracket['end']<=b<=bracket['note'] and
          data['duration_ns']<=b-a and same(route.coverage[n],dict(info,coverage=census)),'sample binding')
    for name in (label+'.json',label+'.bin','vm-video/'+label+'.bin'):
        route.files.add(f's{n:02}/'+name)
    state = dict(frame=route.frame,ticks=record['ticks'],ppu=snap['ppu'],flags=first['vm_flags4k'],
                 backing=first['vm_backing4k'],pages=snap['pages'],ram=data['sha256'],video=census['videoSha256'])
    record.update(phase=phase,startNs=a,endNs=b,elapsedUs=int(snap['elapsed']['seconds']*1e6),
                  census=census,combinedCoverageComplete=True,ramSha256=data['sha256'],
                  stateSha256=sha256(encode(state)).hexdigest())
    if route.last is not None:
        prev = route.samples[-1]
        if prev['frame']==route.frame:
            check(a-prev['endNs']>=10**9 and same(route.last,snap) and
                  prev['stateSha256']==record['stateSha256'],'pause drift or short interval')
        else:
            original.progress(route.last,snap)
    route.samples.append(record)
    route.last = snap
    return record


def compare(reports):
    """/// Require identical machine state at both ends, ignoring only process-local provenance."""
    check(list(reports)==list(BRANCHES),'launch order')
    for field in ('pid','launchId'):
        check(len({r['runtime'][field] for r in reports.values()})==4,'reused '+field)
    for n,frame in enumerate((1,11)):
        observed = [r['samples'][n] for r in reports.values()]
        check(all(s['frame']==frame for s in observed) and len({s['stateSha256'] for s in observed})==1,
              f'branch state mismatch F{frame}')
    return [s['stateSha256'] for s in reports['A1']['samples']]
