"""Offline source audit of the PS3 R4 producer. Never launches RPCS3 or changes its capabilities."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

PINS = {
    'System.cpp': 'fc4811472eb12f796f0b66239106f691d5df842c539e70b9c6cec1d5a0912f27',
    'emucap_rpcs3.cpp': 'fe5f4fb02c4f2d012c1efb478e8c34acfb9c949ad679e1f937aeed8f55505ffa',
    'emucap_producer.cpp': '1b41ced962063132eceafbf10d401228f369b2c580166966ddc399a7d78c1eea',
    'emucap_producer.h': '4490c034c5126108323621743ca11b1ecca5d327790b56bf127c422601201afa',
    'catalog.json': '52efe71ef90e36982543ddc77d2b66d349b363a01b939642eed0337b9c52eba6',
    'exceptions.json': 'e8632c5c4f6ceedc304b3297e45453f6e880f8b83c13ee5c875dad458afa8304',
    'state_binding.rs': 'ba338054a66b770d7c5cc0ae9843271835c124a78c29cd644158200f4c8a7650',
}


def source_audit(folder):
    """Require exact source bytes and identify the shutdown cycle and transport requirements."""
    files = {}
    for name, pin in PINS.items():
        raw = (folder/name).read_bytes()
        if sha256(raw).hexdigest() != pin:
            raise ValueError('source changed, re-audit required: '+name)
        files[name] = raw.decode('utf-8')

    def line(file, marker):
        """Locate a reviewed statement for the report without matching similar methods."""
        source = files[file]
        return dict(source=file, line=1+source.count('\n', 0, source.index(marker)), statement=marker)

    backend = 'emucap_rpcs3.cpp'
    producer = 'emucap_producer.cpp'
    catalog = json.loads(files['catalog.json'])
    state = [f for f in catalog['features'] if f['id'] in ('state.save', 'state.load')]
    exceptions = [e for e in json.loads(files['exceptions.json'])['exceptions']
                  if e['scope'].get('adapter') == 'rpcs3']
    return dict(qualification=False, supported=False, sources=PINS, contracts=state,
                exceptions=[e['id'] for e in exceptions],
                unavailable=[line(backend, 'bool supports_state() const override { return false; }'),
                             line(producer, '&& !backend_.supports_state()) continue;')],
                shutdownCycle=[line(producer, 'backend_.save_state(payload, error)'),
                               line('System.cpp', 'void Emulator::Kill('),
                               line('System.cpp', 'emucap_rpcs3_stop();'),
                               line(backend, 'g_producer->stop();'),
                               line(producer, 'service_.join();')],
                restore=[line('System.cpp', 'm_ar = make_savestate_reader(m_path);'),
                         line('state_binding.rs', 'const DIGEST_DOMAIN:'),
                         line('emucap_producer.h', 'virtual bool restarts_to_load() const { return false; }'),
                         line(producer, 'startup_ready && restore_validated_.load()'),
                         line(backend, 'return g_flips.load();')])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sources', type=Path)
    print(json.dumps(source_audit(parser.parse_args().sources), indent=2))
    raise SystemExit(2)  # Reviewed, explicitly unavailable. Never return readiness.
