"""Offline view of all VM page classes, even for a rejected read plan."""
import json
from pathlib import Path
import sys
from census import decode

LIMITS = ((16, "low"), (0x10000, "private"), (0x30000, "main"),
          (0xc0000, "dynamic"), (0xd0000, "video"), (0xe0000, "stack"),
          (0xe8000, "spuReserved"), (0x100000, "spuGroupRange"))


def describe(status):
    """Split at each VMA class, permission and static area boundary."""
    flags = decode(status["vm_flags4k"])
    mirror = decode(status["vm_backing4k"], 63)
    a = b = cursor = 0
    for limit, area in LIMITS:
        while cursor < limit:
            _, x, permission = flags[a]
            _, y, backing = mirror[b]
            stop = min(x, y, limit)
            yield dict(start=f"{cursor*4096:#010x}", area=area, pages=stop-cursor,
                       flags=permission, mirror=backing)
            cursor = stop
            a += cursor == x
            b += cursor == y


if __name__ == "__main__":
    snapshot = json.loads(Path(sys.argv[1]).read_bytes())
    for run in describe(snapshot.get("first", snapshot)):
        print(json.dumps(run))
