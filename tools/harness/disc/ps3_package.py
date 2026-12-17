"""Validate a loose Core package produced by the local PS3 SDK."""
import argparse
import json
from pathlib import Path
import struct
import sys


def check(image, normal, fake):
    """Match both embedded ELF headers and the executable section of the debug SELF."""
    if len(image) < 64 or image[:7] != b'\x7fELF\x02\x02\x01' or struct.unpack_from('>HH',image,16) != (2,21):
        raise ValueError('expected big endian PPU ELF64 executable')
    entry, programs, table = struct.unpack_from('>3Q', image,24)
    width, count, stride, sections, string_index = struct.unpack_from('>5H', image,54)
    if width != 56 or not count or programs+count*width > len(image):
        raise ValueError('invalid program table')
    if stride != 64 or string_index >= sections or table+stride*sections > len(image):
        raise ValueError('invalid section table')
    names, length = struct.unpack_from('>QQ', image,table+string_index*stride+24)
    strings = image[names:names+length]
    if len(strings) != length or b'.symtab\0' not in strings:
        raise ValueError('missing PPU symbols')
    for container in ((normal,fake) if normal is not None else (fake,)):
        if len(container)<128 or container[:8] != b'SCE\0\0\0\0\2':
            raise ValueError('invalid SELF')
        elf, ph = struct.unpack_from('>QQ',container,48)
        # sprxlinker stamps the PS3 OSABI in the stripped copy.
        expected = image[:7]+b'\x66'+image[8:32]
        if container[elf:elf+32] != expected or container[ph:ph+count*width] != image[programs:programs+count*width]:
            raise ValueError('SELF header and ELF layout differ')
    start, size = struct.unpack_from('>QQ',fake,16)
    if start+size != len(fake):
        raise ValueError('truncated debug SELF')
    for index in range(sections):
        row = table+index*stride
        name = struct.unpack_from('>I',image,row)[0]
        if strings[name:name+6] == b'.text\0':
            address, offset, length = struct.unpack_from('>QQQ',image,row+16)
            if not length or offset+length > min(size,len(image)):
                raise ValueError('invalid executable section')
            if image[offset:offset+length] != fake[start+offset:start+offset+length]:
                raise ValueError('debug SELF has different code')
            return dict(entry=entry, text_address=address,text_size=length,text_offset=offset,
                        fake_offset=start+offset,elf_size=len(image),self_size=len(normal) if normal else 0)
    raise ValueError('no PPU code section')


def verify(folder):
    """Verify all retained artifacts, their original CLI content and SDK layout."""
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'iteration'))
    import ps3_native as native
    receipt = json.loads((folder/'receipt.json').read_bytes())
    for name in [native.ELF,native.FAKE]:
        if name not in receipt['products']:
            raise ValueError('missing executable digest')
    for name,digest in receipt['products'].items():
        if native.sha(folder/name) != digest:
            raise ValueError('product hash mismatch '+name)
    assets = native.tree(folder/'USRDIR/content')
    if assets != receipt['content'] or assets != native.tree(native.PAIR/'A/staged-content'):
        raise ValueError('unexpected game content')
    normal = (folder/native.SELF).read_bytes() if native.SELF in receipt['products'] else None
    layout = check((folder/native.ELF).read_bytes(), normal, (folder/native.FAKE).read_bytes())
    if layout != receipt['layout']:
        raise ValueError('stale layout')
    return dict(assets=len(assets), **layout)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders',type=Path,nargs='+')
    for path in parser.parse_args().folders:
        print(json.dumps(verify(path)))
