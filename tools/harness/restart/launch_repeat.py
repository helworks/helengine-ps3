"""Prepare a separate, offline R7 input-replay audit using the sealed collector."""
from hashlib import sha256
from pathlib import Path
import secrets
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent/'saveload'), str(HERE.parent/'runtime')]
from build_elapsed import assemble, replace, send
import package

PIN = '55e1c6214be5fc4218859c12c2d4566e09185684f70198726592d9168845d6a8'


def kit():
    """Keep the approved capture workflow intact and derive an isolated no-video entry point."""
    if package.build()[1] != PIN:
        raise ValueError('collector changed')
    root = HERE.parent/'runtime'
    source = (root/'session.py').read_text()
    source = replace(source, "        if mode == 'warmup':",
                     "        if mode in repeat.BRANCHES:\n"
                     "            repeat.collect(*args, mode)\n"
                     "        elif mode == 'warmup':")
    source = replace(source, 'import socket', 'import socket\nimport repeat')
    source = replace(source, '    if mode != \'census\':\n        from native import Recorder',
                     '    if mode == "census":\n'
                     '        return repeat.run(BASE, generation, build, digest, display)\n'
                     '    if mode != \'census\':\n        from native import Recorder')
    compile(source, 'session.py', 'exec')
    script = (root/'launch.sh').read_text()
    script = script[:script.index('    rc=0')] + """    timeout -k 10 1200 python3 -B -u /audit/session.py'
"""
    script = replace(script, 'tools=$(cd "$(dirname "$0")/.." && pwd -P)',
                     'tools=/mnt/media_8tb_1/helworks-runs/ps3-harness/tools-'+PIN[:12])
    script = replace(script, '  -w /tmp "$image" bash -ec',
                     '  --mount "type=bind,src=$(pwd -P),dst=/audit,readonly" -e PYTHONPATH=/runtime \\\n'
                     '  -w /tmp "$image" bash -ec')
    return assemble({'session.py':source.encode(), 'run.sh':script.encode(),
                     'repeat.py':(HERE/'repeat.py').read_bytes().replace(b'\r\n', b'\n')})


if __name__ == '__main__':
    pin, data = kit()
    name = 'ps3-repeat-'+secrets.token_hex(6)
    print(name, sha256(data).hexdigest(), flush=True)
    send(pin, data, 'tools-'+name, f'bash run.sh census {name} {PIN}')
