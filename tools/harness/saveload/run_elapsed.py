"""Launch the Demo Disc in the offline collector image with no evidence archive."""
import re
from hashlib import sha256
import secrets
import sys
from build_elapsed import HERE, RUNS, assemble, build, replace, send


def package(digest, receipt):
    if not all(re.fullmatch('[a-f0-9]{64}', h) for h in (digest, receipt)):
        raise ValueError('build.json and binary SHA-256 required')
    runtime = HERE.parent/'runtime'
    script = (runtime/'launch.sh').read_text()
    if sha256(script.encode()).hexdigest() != '2a30f843da0ab36b83fce13b5cfc1725c6eefefa6c9213f0a53f8291e26fc133':
        raise ValueError('review changes to the isolated launcher before deriving a new run')
    build_pin, _ = build()
    start = script.index('runs=')
    end = script.index('\npin=')
    body = '#!/usr/bin/env bash\nset -euo pipefail\numask 077\ntools=$(pwd -P)\n'+script[start:end]
    body += f'''
artifact={RUNS}/build-elapsed-{build_pin[:16]}
binary={digest}
echo "{build_pin}  $artifact/recipe.sha256" | sha256sum --quiet -c -
(cd "$artifact" && sha256sum --quiet -c recipe.sha256 && python3 -B verify.py . {receipt})
(
'''
    body += script[script.index('    cd "$base"'):script.index('\nverify\n')]
    body += '''
exec 9<"$root/build/.emucap-linux-slots/7.lock"
flock -n 9 || exit 75
ram=10
data=5
awk '/MemAvailable:/ { exit ($2 < 14*1024*1024) }' /proc/meminfo
'''
    run = script[script.index('docker run '):script.index('  --mount "type=bind,src=$tools/runtime')]
    run = replace(run, '-e PS3_HARNESS_MODE="$mode"', '-e PS3_HARNESS_MODE=census')
    run = replace(run, '  "${media[@]}" \\\n', '')
    body += run.replace('$runs/build-r7/', '$artifact/')
    body += '  --mount "type=bind,src=$tools,dst=/runtime,readonly" \\\n'
    body += script[script.index('  -w /tmp "$image"'):script.index('    rc=0')]
    body += '''    timeout -k 10 600 python3 -B /runtime/probe_elapsed.py'
'''
    files = {'run.sh': body.encode(), 'probe_elapsed.py': (HERE/'probe_elapsed.py').read_bytes(),
             'pause_collect.py': (runtime.parent/'collect/pause_collect.py').read_bytes()}
    for name in ('identity.py', 'session.py'):
        files[name] = (runtime/name).read_bytes()
    return assemble(files)


if __name__ == '__main__':
    pin, raw = package(*sys.argv[1:])
    send(pin, raw, 'probe-elapsed-'+secrets.token_hex(5), 'bash run.sh')
