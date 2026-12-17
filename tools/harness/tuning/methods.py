"""Compare corresponding RSX methods without exposing raw arguments or guest data."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from compare import audit, require


def stream(path, digest):
    """Read the verified trace again and preserve flip boundaries and register order."""
    checksum = sha256()
    frame = 1
    with path.open('rb') as source:
        for line in source:
            checksum.update(line)
            if line.startswith(b'F '):
                frame += 1
            elif line.startswith(b'C '):
                _, offset, value = line.split()
                yield frame, int(offset), int(value)
    require(checksum.hexdigest()==digest, 'trace changed during comparison')


def differences(first, second):
    """Only count differing values if both traces have identical register sequences per flip."""
    frames = set()
    changed = Counter()
    for a,b in zip(first,second,strict=True):
        require(a[:2]==b[:2], 'different frame or register sequence')
        if a[2]!=b[2]:
            frames.add(a[0])
            changed[hex(a[1])] += 1
    return dict(first=min(frames,default=None),last=max(frames,default=None),
                frames=len(frames),words=sum(changed.values()),byOffset=dict(changed))


def compare_words(first, second):
    """Verify independent launches and stream only the register observations for pairing."""
    a, b = audit(first)[0], audit(second)[0]
    require(a['launchId']!=b['launchId'], 'same launch')
    return differences(stream(first/'rsx.log',a['traceSha256']),
                       stream(second/'rsx.log',b['traceSha256']))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('first',type=Path)
    parser.add_argument('second',type=Path)
    args = parser.parse_args()
    print(json.dumps(compare_words(args.first,args.second),sort_keys=True))
