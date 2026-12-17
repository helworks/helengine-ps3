// SPDX-License-Identifier: GPL-2.0-or-later
#include "vm_census.h"
#include <cassert>
#include <sstream>
#include <sys/mman.h>
#include <unistd.h>

/// Exercise Linux mapping discovery with one memfd, without reading its bytes.
static void live_mapping() {
    const auto length = 2ull << 32;
    auto* base = static_cast<char*>(mmap(nullptr, length, PROT_NONE,
        MAP_ANONYMOUS | MAP_PRIVATE | MAP_NORESERVE, -1, 0));
    assert(base != MAP_FAILED);
    auto* mirror = base + (1ull << 32);
    int fd = memfd_create("vm-test", MFD_CLOEXEC);
    assert(fd >= 0 && ftruncate(fd, 4096) == 0);
    assert(mmap(base, 4096, PROT_NONE, MAP_SHARED | MAP_FIXED, fd, 0) == base);
    assert(mmap(mirror, 4096, PROT_READ | PROT_WRITE,
                MAP_SHARED | MAP_FIXED, fd, 0) == mirror);
    std::ifstream maps("/proc/self/maps");
    assert(ps3_census::backing(maps, reinterpret_cast<std::uintptr_t>(base),
        reinterpret_cast<std::uintptr_t>(mirror)) == "1:63,1048575:1");
    assert(munmap(base, length) == 0 && close(fd) == 0);
}

/// Test host metadata only, including protected video and a wrong mirror offset.
int main() {
    live_mapping();
    std::istringstream maps(
        "200000000-200001000 ---s 00000000 00:01 777 /memfd:test\n"
        "200001000-200002000 r--s 00001000 00:01 777\n"
        "200002000-200003000 r--s 00000000 00:01 777\n"
        "2c0000000-2c0001000 ---s 00000000 00:01 778\n"
        "300000000-300003000 rw-s 00000000 00:01 777\n"
        "3c0000000-3c0001000 rw-s 00000000 00:01 778\n");
    assert(ps3_census::backing(maps, 0x200000000, 0x300000000)
           == "2:63,1:31,786429:0,1:63,262143:0");
    std::istringstream bad("incomplete");
    assert(ps3_census::backing(bad, 0x200000000, 0x300000000) == "invalid");
    assert(ps3_census::encode([](unsigned addr) {
        return addr == 0xfffff000 ? 129 : 0;
    }) == "1048575:0,1:129");
    assert(ps3_census::encode([](unsigned addr) {
        return (addr >> 12) & 1;
    }) == "overflow");
}
