"""Resolve Code Iteration identity and observations using a frozen PPU VM reader."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

if __package__:
    from .elf import Elf, require
    from .guest import Guest
else:
    from elf import Elf, require
    from guest import Guest


def sha(data):
    """Return the lowercase SHA-256 of one exact linked region."""
    return hashlib.sha256(data).hexdigest()


class Binding:
    """Tie observed update receivers and presentation arithmetic to one native package."""

    def __init__(self, folder):
        """Verify the SELF linkage, field accessors, dispatch and Code arithmetic."""
        self.elf = Elf(folder)
        self.regions = {}
        self.tables = {}
        self.core, size = self.elf.symbol('_ZN4Core8InstanceE')
        require(size == 8, 'Core pointer width')
        for name, prefix in (
            ('_ZN15UpdateComponent13get_OwnerCoreEv', 'e8630010 4e800020'),
            ('_ZN4Core17get_ObjectManagerEv', 'e8630020 4e800020'),
            ('_ZN13ObjectManager15get_UpdateablesEv', 'e8630018 4e800020'),
            ('_ZN13ObjectManager22get_UpdateableCapacityEv', 'e9230018 e9490018 e8690008'),
            ('_ZN13TextComponent8get_TextB5cxx11Ev', 'fbc1fff0 ebc40078'),
            ('_ZN4Core23get_TotalElapsedSecondsEv', 'c8230260 4e800020'),
        ):
            require(self.elf.function(name)[1].startswith(bytes.fromhex(prefix)), 'changed '+name)
        for phase, cls in [('menu', '13MenuComponent'), ('scene', '21HarnessSceneComponent')]:
            self._dispatch(phase, cls)
        self._arithmetic()

    def _dispatch(self, phase, cls):
        """Follow the vtable's secondary update thunk back to the full receiver entry."""
        key = 'N'+cls+'6UpdateEv'
        pc, code, desc, _ = self.elf.function('_Z'+key)
        start, thunk, adjust, _ = self.elf.function('_ZThn64_'+key)
        branch = 0x48000000 | ((pc-start-4) & 0x03fffffc)
        require(-(1<<25) <= pc-start-4 < (1<<25)
                and thunk == struct.pack('>II', 0x3863ffc0, branch), 'wrong receiver thunk')
        table, n = self.elf.symbol('_ZTV'+cls)
        require(n == 184, 'short update table')
        raw = self.elf.read(table, n)
        require(raw == self.elf.read(table, n, True)
                and raw[120:136] == struct.pack('>Qq', desc, -64)
                and raw[176:184] == struct.pack('>Q', adjust), 'wrong dispatch '+phase)
        self.tables[phase] = table
        self.regions[phase] = pc, code
        self.regions[phase+'Thunk'] = start, thunk
        self.regions[phase+'Table'] = table, raw

    def describe(self):
        """Return linked addresses and hashes without exposing executable contents."""
        return dict(core=self.core, gain=self.gain, regions={
            key: dict(address=addr, size=len(data), sha256=sha(data))
            for key, (addr, data) in self.regions.items()})

    def code(self, read):
        """Validate all selected executable and dispatch bytes against the running VM."""
        guest = Guest(read)
        for key, (address, expected) in self.regions.items():
            require(guest.block(address, len(expected)) == expected, 'runtime mismatch '+key)
        return self.describe()

    def sample(self, read, phase):
        """Resolve an active receiver by registration, without assuming an execution stop."""
        require(phase in self.tables, 'expected menu or scene')
        guest = Guest(read)
        core = guest.pointer(self.core)
        component = guest.component(core, self.tables[phase])
        require(guest.pointer(component+16) == core, 'different OwnerCore')
        result = dict(phase=phase, core=core, component=component, **guest.elapsed(core+608))
        if phase == 'scene':
            result.update(self.scene(guest, component))
        require(guest.pointer(self.core) == core
                and guest.elapsed(core+608)['elapsedRaw'] == result['elapsedRaw'], 'guest advanced')
        return result

    def scene(self, guest, component):
        """Check the Code scenario and compare live HUD strings to Tick and linked gain."""
        scenario, = struct.unpack('>I', guest.block(component+76, 4))
        require(scenario == 6, 'not Code')
        state = guest.pointer(component+128)
        raw = guest.block(state+8, 4)
        tick, = struct.unpack('>I', raw)
        updates = guest.text(component+144)
        held = guest.text(component+152)
        seen = guest.text(component+160)
        expected = (tick*self.gain+1) & 0xffffffff
        require(updates == f'GAME UPDATES {tick}' and held == f'REV 1  GAIN {self.gain}'
                and seen == f'RESULT {expected}', 'HUD disagrees with Tick or gain')
        require(guest.pointer(component+128) == state and guest.block(state+8, 4) == raw,
                'scene advanced')
        return dict(scenario=scenario, state=state, tick=tick, tickAddress=state+8,
                    tickRaw=raw.hex(), gain=self.gain, result=expected,
                    updates=updates, held=held, seen=seen)

    def _arithmetic(self):
        """Check the PPC shift/add sequence, its formatter constants and every scene offset."""
        cls = '_ZN21HarnessSceneComponent'
        pc, code, _, toc = self.elf.function(cls+'11PresentCodeEv')
        self.regions['present'] = pc, code
        for suffix, name in [('8CodeGainE', 'gain'), ('12CodeRevisionE', 'revision')]:
            addr, n = self.elf.symbol(cls+suffix)
            value = self.elf.read(addr, n)
            require(n == 4 and self.elf.read(addr, n, True) == value, 'wrong '+name)
            self.regions[name] = addr, value
            offset = 0xa0 if name == 'gain' else 0x78
            load, disp = struct.unpack_from('>Hh', code, offset)
            require(load == 0xe882 and disp%4 == 0 and
                    self.elf.read(toc+disp, 8, True) == struct.pack('>Q', addr), 'bad TOC '+name)
            self.regions[name+'TOC'] = toc+disp, struct.pack('>Q', addr)
        self.gain = int.from_bytes(self.regions['gain'][1], 'big')
        require(self.gain in (3, 5) and self.regions['revision'][1] == struct.pack('>I', 1),
                'wrong Code constants')
        shift = 0x5529083c if self.gain == 3 else 0x5529103a
        require(code[0x28:0x44] == struct.pack('>7I', 0xe9290080, 0x81490008, 0x7d495378,
                shift, 0x7d295214, 0x39290001, 0x913f0268), 'wrong Tick arithmetic')
        require(code[0x48:0x4c] == bytes.fromhex('e9290098')
                and code[0x150:0x154] == bytes.fromhex('e92900a0'), 'wrong HUD fields')
        for name, offset, word in (
            (cls+'12get_ScenarioEv', 20, '8129004c'),
            (cls+'12PresentStateEv', 48, 'e9290090'),
            ('_ZN13TextComponent8get_TextB5cxx11Ev', 44, 'eb840070'),
            ('_ZN4Core13AdvanceUpdateEdd', 84, 'c81f0260'),
            ('_ZN4Core13AdvanceUpdateEdd', 128, 'd81f0260'),
        ):
            require(self.elf.function(name)[1][offset:offset+4] == bytes.fromhex(word), 'wrong '+name)


def verify_pair(a, b):
    """Allow only the reviewed shift change in the entire linked executable section."""
    require((a.gain, b.gain) == (3, 5), 'expected A then B')
    require(a.core == b.core and a.tables == b.tables, 'moved guest roots')
    address = a.elf.layout['text_address']
    size = a.elf.layout['text_size']
    require((address, size) == (b.elf.layout['text_address'], b.elf.layout['text_size']),
            'changed text layout')
    for key, (pc, data) in a.regions.items():
        other, body = b.regions[key]
        require(pc == other and (key in ('present', 'gain') or data == body),
                'changed region '+key)
    shift = a.regions['present'][0]+0x34
    expected = bytearray(a.elf.read(address, size))
    struct.pack_into('>I', expected, shift-address, 0x5529103a)
    require(expected == b.elf.read(address, size), 'unexpected PPU text change')
    return dict(shiftAddress=shift, gainAddress=a.regions['gain'][0],
                textAddress=address, textSize=size, before=a.describe(), after=b.describe())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', nargs='+', type=Path)
    args = parser.parse_args()
    if len(args.folder) > 2:
        parser.error('pass one native folder or an ordered pair A B')
    builds = [Binding(folder) for folder in args.folder]
    report = builds[0].describe() if len(builds) == 1 else verify_pair(*builds)
    print(json.dumps(report, sort_keys=True))
