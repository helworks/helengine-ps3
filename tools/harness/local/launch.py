"""Private local PS3 MCP. The check mode never starts RPCS3 or a display."""
import argparse
import base64
import hashlib
from contextlib import contextmanager
import json
from pathlib import Path, PurePosixPath
import queue
import struct
import subprocess
import threading
import time
import uuid

if __package__:
    from . import dev_cache
    from .ps3_stage import ARCHIVE, MARKERS, ROOT, IMAGE, HERE, check, image
else:
    import dev_cache
    from ps3_stage import ARCHIVE, MARKERS, ROOT, IMAGE, HERE, check, image


def command(parent, name, cache=None, decoder='llvm'):
    """<summary>Expose just the pinned inputs and optional read-only version directory.</summary>"""
    check(image(), 'stage the pinned Docker image first')
    args = ['docker', 'run', '-i', '--rm', '--init', '--pull=never', '--name', name,
            '--network=none', '--read-only', '--cap-drop=ALL', '--security-opt=no-new-privileges',
            '--user=1000:1000', '--cpus=2', '--memory=8g', '--memory-swap=8g', '--pids-limit=512',
            '--shm-size=2g', '--tmpfs', '/tmp:rw,exec,size=4g,mode=1777',
            '-e', 'ARCHIVE=' + ARCHIVE, '-e', 'MARKERS=' + MARKERS, '-w', '/tmp']
    mounts = [(ROOT / 'private.tar', '/private.tar'), (ROOT / 'markers.tar', '/markers.tar'),
              (HERE / 'private.sh', '/private.sh')]
    if parent is not None:
        check(Path(parent).is_dir(), 'expected game parent directory')
        mounts.append((Path(parent), '/game'))
    for path, destination in mounts:
        args.extend(['--mount', f'type=bind,src={path.resolve(strict=True)},dst={destination},readonly'])
    if cache is not None:
        args.extend(['--mount', f'type=bind,src={cache},dst=/dev-llvm'])
    mode = 'interpreter' if decoder == 'interpreter' else 'session'
    return args + [IMAGE, 'bash', '/private.sh', 'check' if parent is None else mode]


class Client:
    """<summary>Own a single synchronous MCP connection across consecutive frozen launches.</summary>"""

    def __init__(self, process, parent, development):
        """<summary>Initialize the private server and cache its bootstrap response.</summary>"""
        self.process = process
        self.parent = parent
        self.development = development
        self.inbox = queue.Queue()
        self.counter = 0
        self.launch_id = None
        threading.Thread(target=self._read, daemon=True).start()
        self.identity = self._rpc('initialize', dict(protocolVersion='2025-06-18', capabilities={},
                                                    clientInfo=dict(name='helworks-ps3', version='1')), 90)
        self._send(dict(jsonrpc='2.0', method='notifications/initialized'))
        self.bootstrap = self.call('bootstrap', {})

    def _read(self):
        """<summary>Stream complete lines and explicitly signal EOF to pending operations.</summary>"""
        for line in self.process.stdout:
            self.inbox.put(line)
        self.inbox.put(None)

    def _send(self, data):
        """<summary>Send one newline-delimited request with no interactive terminal.</summary>"""
        self.process.stdin.write(json.dumps(data, allow_nan=False).encode() + b'\n')
        self.process.stdin.flush()

    def _rpc(self, method, params, timeout):
        """<summary>Require an exact reply identifier and propagate transport errors.</summary>"""
        self.counter += 1
        self._send(dict(jsonrpc='2.0', id=self.counter, method=method, params=params))
        deadline = time.monotonic() + timeout
        while True:
            line = self.inbox.get(timeout=max(0, deadline - time.monotonic()))
            check(line, 'private MCP closed unexpectedly')
            message = json.loads(line)
            if 'id' not in message:
                continue
            check(message['id'] == self.counter, 'unexpected MCP response')
            if 'error' in message:
                raise RuntimeError(str(message['error'])[:1000])
            return message['result']

    def call(self, name, params=None, timeout=480):
        """<summary>Execute a PS3 task, returning structured data or the image reply.</summary>"""
        args = dict(params or {})
        check(not name.startswith('live'), 'no live session in local testing')
        if name == 'launch':
            check(self.parent is not None and not self.launch_id, 'stop the previous launch first')
            path = PurePosixPath(args['content_path'])
            if self.development:
                dev_cache.verify_slot(path)
            check(path.is_relative_to('/game') and '..' not in path.parts
                  and path.suffix.lower() in ('.self', '.elf', '.bin'), 'invalid /game content')
            check(args.get('system', 'ps3') == 'ps3' and not args.get('display') and not args.get('sound')
                  and args.get('start_frozen', True) is True, 'requires frozen private PS3')
            args.update(system='ps3', start_frozen=True, display=False, sound=False)
            args.setdefault('name', 'ps3_session')
        elif name == 'stop':
            check(self.launch_id and args.get('launch_id') == self.launch_id, 'wrong launch ID')
        elif name == 'screenshot':
            check(not args, 'internal image only')
        result = self._rpc('tools/call', dict(name=name, arguments=args), timeout)
        if result.get('isError'):
            raise RuntimeError(f'{name}: {str(result.get("content"))[:1200]}')
        obj = result.get('structuredContent')
        if name == 'screenshot':
            return result
        if obj is None:
            text = next(part['text'] for part in result['content'] if part['type'] == 'text')
            obj = json.loads(text)
        if name == 'launch':
            check(obj.get('launched') and obj['runtime_instance']['start_frozen'], str(obj)[:1000])
            self.launch_id = obj['launch_id']
        if name == 'stop':
            check(obj['stopped'] and obj['launch_id'] == self.launch_id and obj['processes']['completed'],
                  'incomplete stop')
            self.launch_id = None
        return obj

    def read(self, memory_type, address, length):
        """<summary>Validate the exact frozen VM range for the PPU witness.</summary>"""
        args = dict(memory_type=memory_type, address=address, length=length)
        data = self.call('read_memory', args)
        check(data['execution_state'] == 'frozen' and all(data[k] == v for k, v in args.items()),
              'wrong PS3 VM observation')
        block = bytes.fromhex(data['hex'])
        check(len(block) == length, 'truncated PS3 VM observation')
        return block

    def frame(self, expected=None):
        """<summary>Read only the internal PS3 flipped buffer as in-memory PNG bytes.</summary>"""
        parts = self.call('screenshot')['content']
        item, = [part for part in parts if part['type'] == 'image']
        data = base64.b64decode(item['data'], validate=True)
        check(item['mimeType'] == 'image/png' and data.startswith(b'\x89PNG\r\n\x1a\n'), 'invalid PNG')
        receipt, = [json.loads(part['text']) for part in parts if part['type'] == 'text']
        proof = receipt['provenance']
        check(receipt['saved_path'] is None and proof['freshness'] == 'current'
              and proof['state'] == 'frozen' and (expected is None or proof['frame'] == expected)
              and (proof['width'], proof['height']) == struct.unpack_from('>II', data, 16)
              and proof['byte_len'] == len(data) and proof['sha256'] == hashlib.sha256(data).hexdigest(),
              'unverified PS3 framebuffer')
        return data

    def stop(self):
        """<summary>Wait for the producer to terminate before the next version is opened.</summary>"""
        return self.call('stop', {'launch_id': self.launch_id})


@contextmanager
def session(parent, *, development=False, decoder='llvm'):
    """<summary>Keep proofs disposable and isolate optional A/B development reuse.</summary>"""
    check(decoder in ('llvm', 'interpreter') and (development or decoder == 'llvm'), 'invalid runtime profile')
    if development and decoder == 'llvm':
        with dev_cache.exclusive(parent) as cache, _session(parent, cache, decoder) as client:
            yield client
    else:
        if development:
            check(Path(parent).resolve(strict=True) == dev_cache.PAIR, 'expected native pair')
        with _session(parent, None, decoder) as client:
            yield client


@contextmanager
def _session(parent, cache, decoder):
    """<summary>Keep one private LLVM cache until Docker removes this bounded session.</summary>"""
    name = 'helworks-ps3-' + uuid.uuid4().hex
    proc = subprocess.Popen(command(parent, name, cache, decoder), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        client = Client(proc, parent, cache is not None or decoder == 'interpreter')
        try:
            yield client
        finally:
            if client.launch_id:
                client.stop()
    finally:
        proc.stdin.close()
        try:
            code = proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'stop', '-t', '5', name], check=True, stdout=subprocess.DEVNULL)
            proc.wait(timeout=15)
            raise
        finally:
            proc.stdout.close()
        check(code == 0, f'private runtime exited {code}')


def smoke(parent, versions, development=False):
    """<summary>Exercise cold boots and stopped generations in a single private container.</summary>"""
    begin = time.monotonic()
    with session(parent, development=development) as client:
        print('setup_s', round(time.monotonic() - begin, 3), flush=True)
        for version in versions:
            check(version.isdecimal(), 'expected numeric slot')
            start = time.monotonic()
            boot = client.call('launch', dict(content_path=f'/game/{version}/helengine_ps3.fake.self'))
            print('frozen', version, boot['launch_id'], flush=True)
            result = client.call('step', dict(count=1), timeout=900)
            check(result['status'] == 'completed' and result['state'] == 'frozen'
                  and result['completed'] == 1, 'first step failed')
            digest = hashlib.sha256(client.frame(result['frame'])).hexdigest()
            print(version, result['frame'], digest, 'boot_to_png_s', round(time.monotonic() - start, 3), flush=True)
            client.stop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--check', action='store_true')
    modes.add_argument('--smoke', type=Path)
    parser.add_argument('--versions', nargs='+', default=['00'])
    parser.add_argument('--development', action='store_true')
    args = parser.parse_args()
    if args.check:
        with session(None) as client:
            check('ps3' in client.bootstrap['supported_system_ids'], 'PS3 unavailable')
            print(json.dumps(client.identity['serverInfo']))
            print('PS3 bootstrap OK')
    else:
        smoke(args.smoke, args.versions, args.development)
