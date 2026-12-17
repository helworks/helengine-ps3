"""Independently review sealed tuning logs. Keep these comparisons private."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from review import review, require, NAMES

HOST = '7bdf67188a644d9ff75096b5a7f375836e5c90b18ca18ec960a10060bf36464f'
GAME = '7bdb2ae1c6f3fd765a2d413f23a5c4b9eda58e1f2fe5eb58a3f7fb4ce42a1af5'


def audit(root):
    """Require one launch, unmodified clocks, acknowledged progression and the original guest."""
    summary = json.loads((root/'summary.json').read_bytes())
    require(summary['emulatorSha256']==HOST and summary['contentSha256']==GAME
            and summary['stopped'] is True and summary['qualification'] is False, 'wrong subject')
    raw = (root/'route.jsonl').read_bytes()
    require(sha256(raw).hexdigest()==summary['routeSha256'], 'route changed')
    requests = [json.loads(line) for line in raw.splitlines()]
    methods = ['bootstrap','launch','status','step','status','step','status','tap','status',
               'tap','status','step','status','stop']
    require(len(requests)==2*len(methods), 'missing command')
    stops = {}
    for name,req,ack in zip(methods,requests[::2],requests[1::2],strict=True):
        require(req['name']==ack['name']==name and req['kind']=='begin' and ack['kind']=='ack'
                and req['ns']<=ack['ns'] and ack['failed'] is False,'unconfirmed command')
        value = ack['reply']
        if name == 'status':
            require(value['runtime_instance']['launch_id']==summary['launchId']
                    and value['state']=='frozen' and value['emulator_build']==summary['build'], 'wrong stop')
            stops[value['frame']] = value
        if name == 'tap':
            require(req['args']==dict(buttons=['cross'],press_frames=4,after_frames=30), 'changed input')
        if name == 'stop':
            require(value['launch_id']==summary['launchId'] and value['stopped'] is True
                    and value['processes']['completed'] is True, 'incomplete stop')
    require(list(stops)==[0,1,125,159,193,260], 'unexpected frame sequence')
    trace = review(root/'rsx.log',[summary['profile'][name] for name in NAMES],260,root/'clock.log')
    require(trace==json.loads((root/'trace.json').read_bytes()) and trace['sha256']==summary['traceSha256']
            and trace['timeTraceSha256']==summary['clockSha256'], 'changed trace')
    for n,value in stops.items():
        require(value['guest_time']['ticks80MHz']==(trace['frames'][n-1]['after'] if n else 0), 'clock disagreement')
        require(value['helworks_io']['run_id']==stops[0]['helworks_io']['run_id'], 'changed media run')
    io = stops[260]['helworks_io']
    require(io==summary['points'][-1]['io'] and sum(trace['registerCounts'].values())==summary['methods']
            and sum(f['draws'] for f in trace['frames'])==summary['draws']
            and trace['reads']==summary['cpuReads'], 'changed totals')
    return summary,trace


def compare(folders):
    """Compare command words, budgets and observed virtual time without estimating hardware MHz."""
    results = []
    launches = set()
    for folder in folders:
        summary,trace = audit(folder)
        require(summary['launchId'] not in launches,'reused generation')
        launches.add(summary['launchId'])
        hashes = [f['methodSha256'] for f in trace['frames']]
        if not results:
            baseline = hashes
        results.append(dict(name=folder.name,profile=trace['profile'],budgets=trace['budgets'],
                            reads=trace['reads'],methods=summary['methods'],draws=summary['draws'],
                            endTicks=trace['frames'][-1]['after'],rsxTicks=trace['rsxMethodTicks'],
                            firstCommandDifference=next((i for i,pair in enumerate(zip(baseline,hashes),1)
                                                         if pair[0]!=pair[1]),None),
                            media=summary['points'][-1]['io'],sha256=trace['sha256']))
    return results


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders',nargs='+',type=Path)
    print(json.dumps(compare(parser.parse_args().folders),sort_keys=True))
