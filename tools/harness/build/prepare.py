"""Derive the R5 ELF identity from the exact adapter diff and publish only after linking."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import shutil

OUT = Path("/out")


def patch(root):
    """Bind the replacement translation unit and new header without a circular ID dependency."""
    lines = []
    for name in ("emucap/emucap_rpcs3.cpp","emucap/vm_census.h"):
        original = Path("/r4")/name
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
    build = "ps3vm-"+hashlib.sha256(raw).hexdigest()[:12]+"@rpcs3-2d103407f871"
    if not args.publish:
        (args.root/"emucap/emucap_build_id.h").write_text('#define EMUCAP_BUILD_ID "'+build+'"\n')
        with (OUT/"r5.patch").open("xb") as file:
            file.write(raw)
        return
    binary = Path("bin/rpcs3").read_bytes()
    if raw!=(OUT/"r5.patch").read_bytes() or not all(marker in binary for marker in
            (build.encode(),b"__emucap_phase_r4",b"vm_flags4k",b"vm_backing4k")):
        raise ValueError("wrong ELF or changed phase/VM overlay")
    with (OUT/"rpcs3").open("xb") as file:
        file.write(binary)
    (OUT/"rpcs3").chmod(0o700)
    with (OUT/"build.json").open("x") as file:
        print(json.dumps(dict(build=build,sha256=hashlib.sha256(binary).hexdigest()),separators=(",",":")),file=file)


if __name__=="__main__":
    main()
