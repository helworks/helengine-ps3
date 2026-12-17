"""Prepare an isolated, disposable host tree after copying the R4 adapter."""
import argparse
from hashlib import sha256
from pathlib import Path

PINS = {
    'Cell/PPUModule.cpp': 'b6917a9efbbb0c46451b07c361abd35318bad5221ca999e11ad633707e299598',
    'Cell/Modules/cellGcmSys.cpp': 'da0aa79d3fe3de5075009da5218111f0686c246bc5d307c4671625bab4c5bc2d',
    'RSX/RSXFIFO.cpp': '5a047a341a19eb4191dcbc535656585c2326445ee4064ab9e1e705d61370b3c3',
    'RSX/RSXThread.cpp': 'f88a071e2ce69125f2ce69e10de1598047f283b8b7fe0a17e12ace340852d3fc',
    'emucap/emucap_rpcs3_time.cpp': 'b7faf29e55fd14a3676f604bdca8c008d3cb29e237c70d8ad0129d1cd7e9817c',
}

HOOKS = {
    'PPUModule.cpp': [
        ('init<lv2_memory_container>(mem_size)', 'init<lv2_memory_container>(helworks_tuning::budget(false, mem_size))', 1)],
    'cellGcmSys.cpp': [
        ('gcm_cfg.local_size = 0xf900000', 'gcm_cfg.local_size = helworks_tuning::budget(true, 0xf900000)', 2)],
    'RSXFIFO.cpp': [
        ('m_ctx->register_state->decode(reg, value);',
         'helworks_tuning::method(reg, value);\n\t\t\tm_ctx->register_state->decode(reg, value);', 1)],
    'RSXThread.cpp': [
        ('m_frame_stats.draw_calls++;', 'm_frame_stats.draw_calls++;\n\t\thelworks_tuning::draw();', 1),
        ('emucap_rpcs3_frame_boundary();',
         'helworks_tuning::display_buffer = info.buffer;\n\t\t\t\temucap_rpcs3_frame_boundary();', 1)],
    'emucap_rpcs3_time.cpp': [
        ('constexpr uint64_t kFrameRate = 60;         // RPCS3 default VBlank rate\n', '', 1),
        ('return g_tb.fetch_add(kTicksPerUs, std::memory_order_relaxed) + kTicksPerUs;',
         'const auto ticks = helworks_tuning::read_cost();\n\treturn g_tb.fetch_add(ticks, std::memory_order_relaxed) + ticks;', 1),
        ('const uint64_t k = t * kFrameRate', 'const uint64_t kFrameRate = helworks_tuning::rate();\n\tconst uint64_t k = t * kFrameRate', 1),
        ('g_tb.store(next > t ? next : t + 1, std::memory_order_relaxed);',
         'g_tb.store(next > t ? next : t + 1, std::memory_order_relaxed);\n'
         '\thelworks_tuning::flip(helworks_tuning::display_buffer, t, next > t ? next : t + 1);', 1),
        ('+1 us per guest time read, usleep/sleep by the requested interval, each flip to the next 1/60 s',
         'private tuning only: read and FIFO costs and flip rate from HELWORKS_RSX_TRACE', 1)],
}


def apply(root):
    """Check every input and hook count before changing any private build file."""
    root = root.resolve(strict=True)
    header = Path(__file__).with_name('helworks_tuning.inc')
    target = root/'RSX'/header.name
    changes = {}
    for relative, expected in PINS.items():
        path = root/relative
        data = path.read_bytes()
        if (path.resolve() != path or path.stat().st_nlink != 1 or sha256(data).hexdigest() != expected):
            raise ValueError('unexpected tuning input '+relative)
        hooks = [('#include "stdafx.h"', '#include "stdafx.h"\n#include "Emu/RSX/helworks_tuning.inc"', 1)]
        for before, after, count in hooks + HOOKS[path.name]:
            if data.count(before.encode()) != count:
                raise ValueError('hook mismatch '+relative+' '+before)
            data = data.replace(before.encode(), after.encode())
        changes[path] = data
    with target.open('xb') as output:
        output.write(header.read_bytes())
    for path, data in changes.items():
        path.write_bytes(data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('emu', type=Path, help='private writable copy of rpcs3/Emu')
    apply(parser.parse_args().emu)
