"""Development-only PS3 Code workload and timings across a private MCP session."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

from launch import session, check
from dev_cache import PAIR, SELF
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from witness.ppu import Binding


def boundary(client, frame):
    """<summary>Require an unchanged frozen generation before and after sampling memory.</summary>"""
    status = client.call('status')
    check(status['runtime_instance']['launch_id'] == client.launch_id and status['state'] == 'frozen'
          and status['frame'] == frame and status['guest_time']['mode'] == 'deterministic',
          'lost frozen generation')


def visit(client, slot):
    """<summary>Check F1, F125, F260 and F280 against one package and its linked HUD.</summary>"""
    info = Binding(PAIR / slot)
    begin = time.monotonic()
    client.call('launch', dict(content_path=f'/game/{slot}/{SELF}'))
    boundary(client, 0)
    for target in (1, 125, 260, 280):
        if target == 260:
            for _ in range(2):
                client.call('tap', dict(buttons=['cross'], press_frames=4, after_frames=30))
            boundary(client, 193)
        frame = client.call('status')['frame']
        result = client.call('step', dict(count=target-frame), timeout=900)
        check(result['completed'] == target-frame and result['frame'] == target, 'wrong frame count')
        boundary(client, target)
        picture = hashlib.sha256(client.frame(target)).hexdigest()
        print(json.dumps(dict(slot=slot, frame=target, png=picture,
                              seconds=round(time.monotonic()-begin, 3))), flush=True)
        if target == 260:
            info.code(client.read)
        if target >= 260:
            sample = info.sample(client.read, 'scene')
            boundary(client, target)
            print(json.dumps(sample), flush=True)
    client.stop()


def run(decoder, slots):
    """<summary>Keep setup time separate from boot, stepping and the scene observation.</summary>"""
    begin = time.monotonic()
    with session(PAIR, development=True, decoder=decoder) as client:
        print('decoder', decoder, 'setup_s', round(time.monotonic()-begin, 3), flush=True)
        for slot in slots:
            visit(client, slot)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('decoder', choices=('llvm', 'interpreter'))
    parser.add_argument('slots', choices=('00', '01'), nargs='+')
    args = parser.parse_args()
    run(args.decoder, args.slots)
