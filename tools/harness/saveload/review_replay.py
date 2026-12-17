"""Validate the structure and internal consistency of private R7 restore summaries."""
import json
from pathlib import Path
import re
import sys

from replay_record import canonical, decode, encode, hash_bytes, require

BUILD = 'ps3vm-e4f2eb375554@rpcs3-2d103407f871'
BINARY = 'ffb058f6c5f725f0b7e9a3373904141b64dbdefafe89ab18a4198d3c95ada9b5'


def sample(state, frame, phase):
    """Use the checkpoint descriptor rules without inferring anything about unobserved RAM."""
    require(state['phase']==phase and state['frame']==frame, 'phase or frame')
    blob = encode({},[['step',frame]],state)
    decode(blob,hash_bytes(blob),{})


def progression(saved, future, frame, phase, count):
    """Ensure the report actually covers movement following the restore."""
    sample(saved,frame,phase)
    sample(future,frame+count,phase)
    require(saved['ticks']<future['ticks'] and saved['ram']!=future['ram'], 'no movement')


def review(data):
    """Check commitments and repeated results. Raw observations remain in server tmpfs."""
    doc = json.loads(data)
    require(canonical(doc)==data and doc['qualification'] is False and doc['stopped'] is True
            and doc['binary']==BINARY and doc['build']==BUILD and doc['generations']==6, 'identity')
    if doc['mode']=='input-replay':
        rows = doc['restores']
        require(doc['rejections']==3 and len(rows)==4, 'restore coverage')
        for row,phase,frame in zip(rows,['scene','boot','menu','scene'],[260,1,125,260],strict=True):
            require(row['phase']==phase and row['loadSeconds']>0
                    and re.fullmatch('[0-9a-f]{64}',row['receipt']), 'record')
            progression(row['saved'],row['continued'],frame,phase,10)
        for k in ('receipt','saved','continued'):
            require(rows[0][k]==rows[-1][k],'repeat load mismatch')
        return [(row['phase'],row['loadSeconds']) for row in rows]
    require(doc['mode']=='timeline-replay','unknown mode')
    rows = doc['visits']
    for i,(row,frame) in enumerate(zip(rows,[127,260,260,280,125,260,260,280],strict=True)):
        require(row['frame']==frame and row['recorded'] is (i!=0)
                and row['reused'] is (i in (1,2,3)) and row['seconds']>0
                and row['branch']==('alternate' if i==6 else 'main'), 'seek mismatch')
    sample(doc['scene'],260,'scene')
    sample(doc['alternate'],260,'menu')
    require(all(doc['scene'][k]!=doc['alternate'][k] for k in ('ram','video')), 'identical branches')
    progression(doc['tip'],doc['continued'],280,'scene',1)
    return [(row['frame'],row['seconds']) for row in rows]


if __name__ == '__main__':
    print(review(Path(sys.argv[1]).read_bytes()))
