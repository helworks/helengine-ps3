"""Route RSX driver notifications to RPCS3's guest clock during deterministic runs."""
from hashlib import sha256
from pathlib import Path
import sys

SOURCE = '14853762399364095518cd41b242b402eed87bcc47aa267d11d5beb92b942b11'


def transform(raw):
    """Modify the two event producers, preserving the normal host-paced path."""
    if sha256(raw).hexdigest()!=SOURCE:
        raise ValueError('unexpected R4 sys_rsx.cpp')
    source = raw.decode('utf-8')
    hook = '#include "Emu/emucap/emucap_rpcs3.h"'
    flip = 'driverInfo.head[1].lastFlipTime = rsx_timeStamp();'
    vblank = 'driverInfo.head[a3].lastSecondVTime.atomic_op'
    stamp = 'const u64 current_time = rsx_timeStamp();'
    for anchor in (hook,flip,vblank,stamp):
        if source.count(anchor)!=1:
            raise ValueError('unexpected RSX hook '+anchor)
    source = source.replace(hook,hook+'\n#include "Emu/emucap/emucap_rpcs3_time.h"')
    source = source.replace(flip,
        'driverInfo.head[1].lastFlipTime = emucap_rpcs3_deterministic() ? emucap_rpcs3_timebase() : rsx_timeStamp();')
    source = source.replace(vblank,
        'const bool emucap_virtual = emucap_rpcs3_deterministic();\n'
        '\t\tconst u64 emucap_ticks = emucap_virtual ? emucap_rpcs3_timebase() : 0;\n'
        '\t\t// The second handler takes microseconds. The first exposes 80 MHz ticks.\n'
        '\t\tif (emucap_virtual) a4 = emucap_ticks / 80;\n'
        '\t\t'+vblank)
    return source.replace(stamp,
        'const u64 current_time = emucap_virtual ? emucap_ticks : rsx_timeStamp();').encode('utf-8')


if __name__=='__main__':
    root = Path(sys.argv[1])
    target = root/'Cell/lv2/sys_rsx.cpp'
    if not Path('/.dockerenv').is_file() or target.is_symlink() or not target.resolve().is_relative_to(root.resolve()):
        raise ValueError('isolated build input required')
    target.write_bytes(transform(target.read_bytes()))
