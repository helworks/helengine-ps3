// SPDX-License-Identifier: GPL-2.0-or-later
#include "vm_video.h"
#include <cassert>
#include <iostream>
#include <sys/mman.h>

/// Use two virtual views of a sparse file, with the base view entirely protected.
int main(int argc, char** argv) {
    using namespace ps3_video;
    assert(argc == 2);
    const auto length = 2ull << 32;
    auto* region = static_cast<char*>(mmap(nullptr, length, PROT_NONE,
        MAP_ANONYMOUS | MAP_PRIVATE | MAP_NORESERVE, -1, 0));
    assert(region != MAP_FAILED);
    auto* mirror = region + (1ull << 32);
    File fd{memfd_create("video", MFD_CLOEXEC)};
    assert(fd.fd >= 0 && ftruncate(fd.fd, capacity) == 0);
    assert(mmap(region+base, capacity, PROT_NONE, MAP_SHARED | MAP_FIXED,
                fd.fd, 0) == region+base);
    assert(mmap(mirror+base, capacity, PROT_READ | PROT_WRITE,
                MAP_SHARED | MAP_FIXED, fd.fd, 0) == mirror+base);
    assert(pwrite(fd.fd, "abc", 3, extent-3) == 3);
    const auto request = std::string(argv[1])+"/request";
    auto take = [&](unsigned n) {
        return capture(argv[1], 7, reinterpret_cast<std::uintptr_t>(mirror),
            [&](unsigned addr) { return addr-base < n ? 163 : 0; },
            [] { return true; }, "1048576:63");
    };
    assert(take(extent).empty());
    std::ofstream(request) << "boot-0:8";
    assert(take(extent) == "label");
    std::ofstream(request) << "boot-0:7";
    assert(take(extent-4096) == "mapping");
    std::ofstream(request) << "boot-0:7";
    const auto receipt = take(extent);
    std::cout << receipt << std::endl;
    assert(receipt.starts_with("boot-0:7:245366784:"));
    std::ofstream(request) << "boot-0:7";
    assert(take(extent) == "output");
    assert(munmap(region, length) == 0);
}
