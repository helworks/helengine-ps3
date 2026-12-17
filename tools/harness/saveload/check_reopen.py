"""Compare an R7 saved Cube Test with a new container restored by its external digest."""
from pathlib import Path
import json
import re
import sys

from replay_record import canonical, hash_bytes, require
from review_replay import BINARY, BUILD, progression


def identity(report, count):
    """Validate the development profile and require full termination of both guests."""
    require(report['build']==BUILD and report['binary']==BINARY and report['qualification'] is False
            and report['mode']=='debug' and report['stopped'] is True
            and report['generations']==count, 'profile')


def verify(first, second):
    """Reject unrelated runs and require the original continuation after reopening."""
    left, right = [json.loads(blob) for blob in (first,second)]
    require(canonical(left)==first and canonical(right)==second, 'unexpected encoding')
    identity(left,1)
    identity(right,2)
    saved, loaded = left['results'], right['results']
    future = ['step 10','sample scene']
    require([r['command'] for r in saved] == [
        'step 125','tap cross 4 30','tap cross 4 30','step 67','persist base scene',*future]
        and [r['command'] for r in loaded] == ['sample scene',*future], 'route')
    require([r['frame'] for r in saved] == [125,159,193,260,260,270,270]
            and [r['frame'] for r in loaded] == [260,270,270], 'wrong steps')
    pin = saved[4]['receipt']
    require(re.fullmatch('[a-f0-9]{64}',pin) and pin==right['reopened'], 'receipt')
    point, after = saved[4]['state'],saved[-1]['state']
    require(point==right['restored']==loaded[0]['state'] and after==loaded[-1]['state'],
            'endpoint or continuation mismatch')
    progression(point,after,260,'scene',10)
    return dict(qualification=False,build=BUILD,binary=BINARY,record=pin,
                reports=[hash_bytes(first),hash_bytes(second)],saved=point,continued=after)


if __name__=='__main__':
    first, second = sys.argv[1:]
    print(json.dumps(verify(Path(first).read_bytes(),Path(second).read_bytes()),indent=2))
