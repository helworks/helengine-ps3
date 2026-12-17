"""Derive the tuning ELF identity from the exact adapter diff and publish only after linking."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path


OUT = Path("/out")


def patch(root):
    """Bind the replacement translation unit and new header without a circular ID dependency."""
    lines = []
    from ninja import UNITS
    for name in sorted({*UNITS,"Emu/emucap/vm_census.h","Emu/helworks_io.h","Emu/RSX/helworks_tuning.inc"}):
        original = Path("/r4")/name[4:] if name.startswith("Emu/emucap/") else Path("/base")/name
        before = original.read_bytes().splitlines(True) if original.exists() else []
        after = (root/name).read_bytes().splitlines(True)
        if before==after:
            raise ValueError(name)
        lines.extend(difflib.diff_bytes(difflib.unified_diff,before,after,
                     ("a/"+name).encode() if before else b"/dev/null",("b/"+name).encode()))
    return b"".join(lines)


def main():
    """Derive the overlay ID before compilation and check it again before export."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--publish",action="store_true")
    args = parser.parse_args()
    raw = patch(args.root)
    build = "ps3tune-"+hashlib.sha256(raw).hexdigest()[:12]+"@rpcs3-2d103407f871"
    if not args.publish:
        (args.root/"Emu/emucap/emucap_build_id.h").write_text('#define EMUCAP_BUILD_ID "'+build+'"\n')
        with (OUT/"tuning.patch").open("wb") as file:
            file.write(raw)
        return
    binary = Path("bin/rpcs3").read_bytes()
    if raw!=(OUT/"tuning.patch").read_bytes() or not all(marker in binary for marker in
            (build.encode(),b"__emucap_phase_r4",b"vm_flags4k",b"vm_backing4k",b"HELWORKS_CPU_READ_TICKS",b"HELWORKS_RSX_TRACE",
            b"HELWORKS_BD_CAPACITY",b"HELWORKS_IO_MODE",b"HDD_WRITE",b"HELWORKS_FLIP_HZ",b"HELWORKS_VRAM_CUT_MIB")):
        raise ValueError("wrong ELF or changed phase/VM overlay")
    with (OUT/"rpcs3").open("xb") as file:
        file.write(binary)
    (OUT/"rpcs3").chmod(0o700)
    with (OUT/"build.json").open("x") as file:
        print(json.dumps(dict(build=build,sha256=hashlib.sha256(binary).hexdigest()),separators=(",",":")),file=file)


if __name__=="__main__":
    main()
