"""Add the opt-in local video backing capture after R5 in a private checkout."""
from hashlib import sha256
from pathlib import Path
import sys

PIN = "c6294e0e23243e59edbf88303f7ce600f151d06a5299be9e3690d9b3011f5137"
BODY = """                if (const auto* dir = std::getenv("HELWORKS_PS3_VM_DIR")) {
                    const auto receipt = ps3_video::capture(dir, pause_generation_,
                        reinterpret_cast<std::uintptr_t>(vm::g_sudo_addr),
                        [](u32 address) { return vm::get_addr_flags(address).second; },
                        [&]() {
                            if (!Emu.IsPaused() || !halted_rsx_->external_interrupt_ack ||
                                halted_rsx_->is_stopped() || g_boot.cancelled()) return false;
                            std::ifstream current("/proc/self/maps");
                            return ps3_census::backing(current,
                                reinterpret_cast<std::uintptr_t>(vm::g_base_addr),
                                reinterpret_cast<std::uintptr_t>(vm::g_sudo_addr)) == backing;
                        }, backing);
                    if (!receipt.empty()) status.set("vm_video", Json(receipt));
                }
""".replace("    ", "\t")


def patch(raw):
    """Pin both the adapter and insertion sites before modifying the copy."""
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("unexpected R5 adapter")
    src = raw.decode()
    for marker, extra in [('#include "vm_census.h"\n', '#include "vm_video.h"\n'),
                          ('\t\t\t\tstatus.set("vm_backing4k", Json(backing));\n', BODY)]:
        if src.count(marker) != 1:
            raise ValueError(marker)
        src = src.replace(marker, marker + extra)
    return src.encode()


if __name__ == "__main__":
    root = Path(sys.argv[1]) / "emucap"
    source = root / "emucap_rpcs3.cpp"
    updated = patch(source.read_bytes())
    with (root / "vm_video.h").open("xb") as f:
        f.write(Path(__file__).with_name("vm_video.h").read_bytes())
    source.write_bytes(updated)
