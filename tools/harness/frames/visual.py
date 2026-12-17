"""/// Review a single continuous private recording from four independent RPCS3 processes."""
from bisect import bisect_left
from evidence import BRANCHES, base, check
from phase_log import NS


def timing(video,reports):
    """/// End every launch allowance at F0 before any advancing step, including JIT warmup."""
    rule = base.capture_rule
    origin = video['origin']
    entries = []
    for name,owner in zip(BRANCHES,video['owners'],strict=True):
        report = reports[name]
        calls = report['calls']
        check(owner['owner']['pid']==report['runtime']['pid'] and
              [c['name'] for c in calls[:7]]==['bootstrap','launch','status','status','step','status','status'] and
              calls[5]['end']<=owner['bound']<=calls[6]['begin'],'wrong game owner or binding point')
        for i,c in enumerate(calls):
            when = (c['begin']-origin)/NS
            if i==2:
                entries.append(dict(event=dict(id=name+'-steady',type='note',t=when,
                                    whatEn=rule.STEADY_NOTE_PREFIX_EN+name)))
            entries.append(dict(event=dict(id=name+str(i),type='note',t=when,tEnd=(c['end']-origin)/NS),
                                raw=dict(tool=c['name'],acknowledged=not c['failed'])))
    check(0<=entries[0]['event']['t'] and
          all(a['event'].get('tEnd',a['event']['t'])<=b['event']['t'] for a,b in zip(entries,entries[1:])),
          'overlapping generations')
    passed,details = rule.capture_timing([t/NS for t in video['grabs']],[t/NS for t in video['packets']],
                                         video['progress'],0.,entries,True,True,launches=4)
    check(passed,'capture timing failed '+str([k for k,v in details['terms'].items() if not v]))
    return details['terms']


def pictures(video,report):
    """/// Compare native RGB grabs in the long step and all thirteen final step intervals."""
    def window(a,b):
        """/// Select original grabs by their half-open monotonic time interval."""
        lo,hi = [bisect_left(video['grabs'],t-video['origin']) for t in (a,b)]
        return video['rgb'][lo:hi]

    block = report['phases']['scene']['blocks']['600']['call']
    moving = window(block['begin'],block['end'])
    check(len(moving)>=90 and len(set(moving))>=10,'insufficient movement during 600 frames')
    steps = [c for c in report['calls'] if c.get('role')=='clip']
    check([c['count'] for c in steps]==[1]*12+[30],'missing final steps')
    a,b = steps[0]['begin']-900_000_000,steps[-1]['end']+900_000_000
    check(report['phases']['scene']['recovery'][-1]['endNs']<=a and
          b<=report['calls'][-1]['begin'],'short clip margin')
    holds = [window(a,steps[0]['begin'])]
    for i,step in enumerate(steps):
        end = steps[i+1]['begin'] if i<12 else b
        holds.append(window(step['end']+200_000_000,end))
    check(all(len(group)>=16 and len(set(group))==1 for group in holds),'unstable image between steps')
    changes = []
    for before,after,step in zip(holds[:-1],holds[1:],steps,strict=True):
        seq = [before[0],*window(step['begin'],step['end']+200_000_000),after[0]]
        count = sum(x!=y for x,y in zip(seq,seq[1:]))
        check(before[0]!=after[0] and (step['count']!=1 or count==1),'wrong visible step')
        changes.append(count)
    return dict(motion=dict(grabs=len(moving),distinct=len(set(moving))),
                videoStepCheck=dict(changes=changes,identicalBetweenSteps=True))
