"""Create a new private RPCS3 source overlay. No checkout files are edited."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
PATCH = HERE / "rpcs3-io.patch"
HEADER = HERE / "helworks_io.h"
PRODUCER = "rpcs3/Emu/emucap/emucap_producer.cpp"
PINS = {
    "rpcs3/main.cpp": {"9ab4d9484e888ff373ecb70b31ae34d588e27b96686dc4f8aefc191569d2b7db"},
    "rpcs3/Emu/Cell/lv2/sys_fs.cpp": {"c19b7c16763a0af33e4869c57143067240bb089384173726c0a7df2af1eaff75"},
    PRODUCER: {
        "1dca71fb9aa93aa2c2c185898982f26574505e00cd3d9b31c00216c5ee7f90ed",
        "1b41ced962063132eceafbf10d401228f369b2c580166966ddc399a7d78c1eea",
    },
}


def prepare(root, out, producer=None):
    """Verify input versions before copying the three translation units into a fresh overlay."""
    sources = {}
    for relative, allowed in PINS.items():
        src = producer if relative == PRODUCER and producer else root / relative
        data = src.read_bytes()
        if sha256(data).hexdigest() not in allowed:
            raise ValueError(f"unexpected RPCS3 source: {src}")
        sources[relative] = data
    out.mkdir(mode=0o700)
    for name, data in sources.items():
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    shutil.copyfile(HEADER, out / "rpcs3/Emu/helworks_io.h")
    for args in (["--check"], []):
        subprocess.run(["git", "apply", "--whitespace=error", *args, str(PATCH)], cwd=out, check=True)
    for name in sources:
        if (out / name).read_bytes() == sources[name]:
            raise ValueError("patch skipped " + name)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--producer", type=Path, help="actual emucap_producer.cpp used by the build")
    options = parser.parse_args()
    prepare(options.root, options.out, options.producer)
