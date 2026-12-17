"""Recompute the tuning binary and patch identity without running RPCS3."""
import argparse
import hashlib
import json
from pathlib import Path


def digest(path):
    """Return the exact digest of a build input or output."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(root,pin):
    """Check an externally pinned receipt against the tuning binary and overlay."""
    if digest(root/"build.json")!=pin:
        raise ValueError("receipt pin")
    receipt = json.loads((root/"build.json").read_bytes())
    build = "ps3tune-"+digest(root/"tuning.patch")[:12]+"@rpcs3-2d103407f871"
    if receipt!=dict(build=build,sha256=digest(root/"rpcs3")):
        raise ValueError("identity mismatch")
    elf = (root/"rpcs3").read_bytes()
    if not elf.startswith(b"\x7fELF") or not all(marker in elf for marker in
            (build.encode(),b"__emucap_phase_r4",b"vm_flags4k",b"vm_backing4k",b"HELWORKS_CPU_READ_TICKS",b"HELWORKS_RSX_TRACE",
            b"HELWORKS_BD_CAPACITY",b"HELWORKS_IO_MODE",b"HDD_WRITE",b"HELWORKS_FLIP_HZ",b"HELWORKS_VRAM_CUT_MIB")):
        raise ValueError("missing ELF markers")
    return receipt


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("pin")
    args = parser.parse_args()
    print(json.dumps(verify(args.root,args.pin)))
