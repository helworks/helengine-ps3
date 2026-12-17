"""PPU ELFv1 symbols and their loaded debug SELF representations."""
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from disc.ps3_package import check


def require(ok, reason):
    """Reject malformed or unlinked data before using a guest address."""
    if not ok:
        raise ValueError(reason)


class Elf:
    """Bind unstripped PPC64 symbols to bytes in the executable used for capture."""

    def __init__(self, folder):
        """Check both SELF headers and the debug payload against the linked ELF."""
        image, normal, fake = [(Path(folder)/('helengine_ps3.'+ext)).read_bytes()
                               for ext in ('elf', 'self', 'fake.self')]
        self.layout = check(image, normal, fake)
        self.image = image
        self.stage = fake[struct.unpack_from('>Q', fake, 16)[0]:]
        ph, sh = struct.unpack_from('>QQ', image, 32)
        count, _, nsec = struct.unpack_from('>HHH', image, 56)
        self.loads = [struct.unpack_from('>II6Q', image, ph+i*56) for i in range(count)]
        sections = [struct.unpack_from('>II4QIIQQ', image, sh+i*64) for i in range(nsec)]
        self.symbols = {}
        for sec in sections:
            if sec[1] != 2:
                continue
            pos, size, link = sec[4:7]
            require(sec[9] == 24 and size%24 == 0 and pos+size <= len(image)
                    and link < nsec and sections[link][1] == 3, 'invalid PPU symbol table')
            start, length = sections[link][4:6]
            require(start+length <= len(image), 'truncated PPU names')
            names = image[start:start+length]
            for off in range(pos, pos+size, 24):
                idx, kind, _, section, va, n = struct.unpack_from('>IBBHQQ', image, off)
                if kind >> 4 in (1, 2) and 0 < section < nsec and n:
                    name = names[idx:names.index(b'\0', idx)].decode('ascii')
                    self.symbols.setdefault(name, []).append((va, n, kind & 15))

    def read(self, va, n, staged=False):
        """Read exactly one unambiguous file-backed PT_LOAD region."""
        offsets = [pos+va-base for typ, _, pos, base, _, size, mem, _ in self.loads
                   if typ == 1 and size <= mem and base <= va < va+n <= base+size]
        require(len(offsets) == 1, 'unmapped or ambiguous PPU range '+hex(va))
        data = self.stage if staged else self.image
        result = data[offsets[0]:offsets[0]+n]
        require(len(result) == n, 'truncated PPU range')
        return result

    def symbol(self, name, kind=1):
        """Resolve a unique object or function, preserving its linked length."""
        entries = self.symbols.get(name, [])
        require(len(entries) == 1 and entries[0][2] == kind, 'unexpected symbol '+name)
        return entries[0][:2]

    def function(self, name):
        """Check the 64-bit descriptor and SDK-generated 32-bit entry and TOC pair."""
        descriptor, size = self.symbol(name, 2)
        pc, toc, env = struct.unpack('>QQQ', self.read(descriptor, 24))
        base = self.layout['text_address']
        require(env == 0 and toc > 0 and pc%4 == size%4 == 0
                and base <= pc < pc+size <= base+self.layout['text_size'], 'bad OPD '+name)
        require(self.read(descriptor, 24, True) == struct.pack('>QQII', pc, toc, pc, toc),
                'debug SELF descriptor differs '+name)
        return pc, self.read(pc, size), descriptor, toc
