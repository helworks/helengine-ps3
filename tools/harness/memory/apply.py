"""Add the paused census to an isolated R4 incremental checkout."""
from hashlib import sha256
from pathlib import Path
import sys

PIN = "fe5f4fb02c4f2d012c1efb478e8c34acfb9c949ad679e1f937aeed8f55505ffa"
BODY = """                static_assert(vm::page_allocated == 128 && vm::page_readable == 1);
                const auto flags = ps3_census::encode([](u32 address) {
                    return vm::get_addr_flags(address).second;
                });
                std::ifstream maps("/proc/self/maps");
                const auto backing = ps3_census::backing(maps,
                    reinterpret_cast<std::uintptr_t>(vm::g_base_addr),
                    reinterpret_cast<std::uintptr_t>(vm::g_sudo_addr));
                status.set("vm_flags4k", Json(flags));
                status.set("vm_backing4k", Json(backing));
""".replace("    ", "\t")


def patch(src):
    """Require the exact adapter and its original paused-only publication site."""
    if sha256(src).hexdigest() != PIN:
        raise ValueError("unexpected R4 source")
    text = src.decode()
    for site, extra in [('#include "vm_map.h"\n', '#include "vm_census.h"\n'),
                        ('\t\t\t\tstatus.set("ppu_pages4k", Json(pages));\n', BODY)]:
        if text.count(site) != 1:
            raise ValueError(site)
        text = text.replace(site, site + extra)
    return text.encode()


if __name__ == "__main__":
    root = Path(sys.argv[1]) / "emucap"
    source = root / "emucap_rpcs3.cpp"
    updated = patch(source.read_bytes())
    with (root / "vm_census.h").open("xb") as f:
        f.write(Path(__file__).with_name("vm_census.h").read_bytes())
    source.write_bytes(updated)
