"""PPU main memory access for a frozen guest or an offline memory snapshot."""
import math
import struct

if __package__:
    from .elf import require
else:
    from elf import require


class Guest:
    """Read only the reviewed PPU ranges via the adapter's VM memory type."""

    def __init__(self, read):
        """Bind a reader that returns exact bytes for (memory type, address, length)."""
        self.read = read

    def block(self, address, n):
        """Require complete main-memory reads, excluding RSX apertures."""
        require(type(address) is int and 0x10000 <= address < address+n <= 0xc0000000
                and n <= 65536, 'bad PPU range')
        data = self.read('vm', address, n)
        require(isinstance(data, bytes) and len(data) == n, 'short PPU read')
        return data

    def pointer(self, address):
        """Read an aligned, non-null 64-bit pointer in the 32-bit guest VM."""
        require(address%8 == 0, 'unaligned pointer field')
        value, = struct.unpack('>Q', self.block(address, 8))
        require(0x10000 <= value < 0xc0000000 and value%8 == 0, 'bad PPU pointer')
        return value

    def elapsed(self, address):
        """Preserve raw binary64 seconds alongside the integer microsecond counter."""
        data = self.block(address, 8)
        seconds, = struct.unpack('>d', data)
        require(math.isfinite(seconds) and 0 < seconds < 2**32, 'bad Core time')
        return dict(elapsedAddress=address, elapsedRaw=data.hex(), elapsedMicros=round(seconds*1e6))

    def component(self, core, table):
        """Find exactly one live receiver through ObjectManager.Updateables and both vptrs."""
        manager = self.pointer(core+32)
        updates = self.pointer(manager+24)
        vector = self.block(updates+8, 24)
        begin, end, capacity = struct.unpack('>3Q', vector)
        require(0x10000 <= begin < end <= capacity < 0xc0000000
                and begin%8 == end%8 == capacity%8 == 0 and end-begin <= 65536, 'bad update list')
        members = self.block(begin, end-begin)
        found = [item-64 for item, in struct.iter_unpack('>Q', members)
                 if self.pointer(item) == table+144]
        require(len(found) == 1, 'missing or ambiguous active component')
        receiver, = found
        require(self.pointer(receiver) == table+16, 'wrong primary vptr')
        require(self.block(updates+8, 24) == vector and self.block(begin, end-begin) == members,
                'update list changed')
        return receiver

    def text(self, field):
        """Decode a non-null ASCII HUD string including its libstdc++ small-string case."""
        address = self.pointer(field)+112
        header = self.block(address, 33)
        data, size = struct.unpack_from('>QQ', header)
        require(header[32] == 0 and 0 < size <= 64, 'invalid HUD header')
        if data == address+16:
            require(size <= 15, 'bad inline string')
        else:
            require(size <= struct.unpack_from('>Q', header, 16)[0], 'bad string capacity')
        raw = self.block(data, size+1)
        require(raw[-1] == 0 and b'\0' not in raw[:-1], 'bad HUD terminator')
        return raw[:-1].decode('ascii')
