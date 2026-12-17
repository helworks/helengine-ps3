"""Restrict a private R7 adapter to the Demo Disc elapsed checkpoint."""
from hashlib import sha256
from pathlib import Path
import sys

PIN = 'fc177feb6c03e70212b0aef5923afaae6f2d2cf68ef50d2e9654af0f00c6f4b6'
REGIONS = '''        regions_.push_back({"vm", 1ull << 32, false, false, read, {}});
        regions_.push_back({"main", 0x10000000, false, true, read, {}});
        regions_.push_back({"elapsed_checkpoint", sizeof(ps3_elapsed::Record), true, false,
            [this](uint64_t a, uint8_t* out, size_t n) { return transfer_elapsed(a, out, nullptr, n); },
            [this](uint64_t a, const uint8_t* in, size_t n) { return transfer_elapsed(a, nullptr, in, n); }});'''


def patch(raw):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('unexpected R7 adapter')
    src = raw.decode()
    start = src.index('\t\tauto write = ')
    end = src.index('\n\t}', start)
    src = src[:start] + REGIONS + src[end:]
    src = src.replace('#include "vm_video.h"', '#include "vm_video.h"\n#include "elapsed.h"')
    src = src.replace('private:\n\tbool boot_ready_', 'private:\n#include "elapsed.inc"\n\tbool boot_ready_')
    # A rejected step must not arm the renderer or release a single actor.
    src = src.replace('completed = 0;\n\t\thalt();', '''completed = 0;
        if (elapsed_.dirty()) { error = "restore elapsed before stepping"; return false; }
        halt();''')
    src = src.replace('void unhalt() override {', '''void unhalt() override {
        if (elapsed_.dirty()) throw std::runtime_error("restore elapsed before resuming");''')
    if src.count('elapsed_.dirty()') != 2 or '#include "elapsed.inc"' not in src:
        raise ValueError('checkpoint hook mismatch')
    return src.encode()


if __name__ == '__main__':
    root = Path(sys.argv[1]) / 'emucap'
    source = root / 'emucap_rpcs3.cpp'
    if (not Path('/.dockerenv').exists() or root.resolve() != root
            or not root.is_mount() or source.is_symlink() or source.stat().st_nlink != 1):
        raise ValueError('isolated adapter required')
    updated = patch(source.read_bytes())
    for name in ('elapsed.h', 'elapsed.inc'):
        with (root/name).open('xb') as target:
            target.write(Path(__file__).with_name(name).read_bytes())
    source.write_bytes(updated)
