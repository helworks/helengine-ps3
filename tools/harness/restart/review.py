"""Check a redacted R7 replay report without access to the server or its raw memory."""
from pathlib import Path
import json
import re
import sys

from repeat import compare, require

BINARY = 'ffb058f6c5f725f0b7e9a3373904141b64dbdefafe89ab18a4198d3c95ada9b5'
BUILD = 'ps3vm-e4f2eb375554@rpcs3-2d103407f871'


def review(doc):
    """Require all observations and a distinct no-input outcome on both late samples."""
    require(set(doc) == {'qualification','binary','build','launches','observations','differences'}
            and doc['qualification'] is False and doc['binary'] == BINARY and doc['build'] == BUILD
            and type(doc['launches']) is int and doc['launches'] == 4, 'identity')
    observations = doc['observations']
    fields = ('flags','backing','ppu','pages','ram','video')
    sizes = set()
    for rows in observations.values():
        ticks = 0
        for row in rows:
            require(type(row['ticks']) is int and row['ticks'] > ticks
                    and type(row['frame']) is int
                    and all(isinstance(row[k], str) and re.fullmatch('[a-f0-9]{64}', row[k]) for k in fields),
                    'invalid timing or digest')
            ticks = row['ticks']
            require(type(row['vmBytes']) is int and 0 < row['vmBytes'] <= 2**32
                    and row['vmBytes'] % 4096 == 0 and type(row['videoBytes']) is int
                    and row['videoBytes'] == 59904*4096, 'invalid layout')
            sizes.add(row['vmBytes']+row['videoBytes'])
        require(len({r['ram'] for r in rows}) == 4, 'no VM progress')
    diff = compare(observations)
    require(doc['differences'] == diff, 'incorrect differences')
    require(not any(diff['repeat'].values()) and not any(diff['split'].values()), 'replay mismatch')
    require(not diff['menu']['1'] and not diff['menu']['125']
            and all({'ram','video'} <= set(diff['menu'][f]) for f in ('260','280')), 'negative control')
    return dict(qualification=False, samples=16, bytesPerSample=sorted(sizes), differences=diff)


if __name__ == '__main__':
    print(json.dumps(review(json.loads(Path(sys.argv[1]).read_bytes()))))
