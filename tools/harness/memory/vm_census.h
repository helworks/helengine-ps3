// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <string>
#include <vector>

namespace ps3_census {
/// One Linux VMA. No address or object identifier escapes the encoder.
struct Region {
    /// First virtual address of this host mapping.
    unsigned long long first;
    /// Exclusive end of the mapping.
    unsigned long long end;
    /// File offset of its first byte.
    unsigned long long offset;
    /// Kernel object number within the backing device.
    unsigned long long inode;
    /// Major number of the backing device.
    unsigned major_id;
    /// Minor number of the backing device.
    unsigned minor_id;
    /// Linux protection and sharing indicators.
    char mode[5];
};

/// Serialize contiguous metadata values in page order, with a hard response cap.
template<class Value>
std::string encode(Value value) {
    std::string result;
    unsigned previous = 0, count = 0;
    auto flush = [&]() {
        if (!result.empty()) result += ',';
        result += std::to_string(count) + ":" + std::to_string(previous);
        return result.size() <= 32768;
    };
    for (unsigned i = 0; i < 0x100000; ++i) {
        const unsigned next = value(i << 12);
        if (next > 255) return "invalid";
        if (count && previous != next) {
            if (!flush()) return "overflow";
            count = 0;
        }
        ++count;
        previous = next;
    }
    return flush() ? result : "overflow";
}

/// Find an entire 4 KiB interval by monotone cursor, without probing it.
inline const Region* find_page(const std::vector<Region>& rows, std::size_t& i,
                               std::uintptr_t address) {
    while (i < rows.size() && rows[i].end <= address) ++i;
    if (i == rows.size() || rows[i].first > address || rows[i].end - address < 4096)
        return nullptr;
    return &rows[i];
}

/// Compare shared VMA identities and object offsets of both guest views.
inline std::string backing(std::istream& maps, std::uintptr_t base, std::uintptr_t mirror) {
    static_assert(sizeof(std::uintptr_t) == 8);
    if (!base || mirror <= base || mirror - base != (1ull << 32) ||
        mirror > UINTPTR_MAX - (1ull << 32)) return "invalid";
    std::vector<Region> rows;
    std::string line;
    while (std::getline(maps, line)) {
        Region v{};
        if (std::sscanf(line.c_str(), "%llx-%llx %4s %llx %x:%x %llu",
                        &v.first, &v.end, v.mode, &v.offset, &v.major_id,
                        &v.minor_id, &v.inode) != 7 || v.first >= v.end)
            return "invalid";
        if (v.end <= base || v.first >= mirror + (1ull << 32)) continue;
        if ((!rows.empty() && rows.back().end > v.first) ||
            v.offset > UINT64_MAX - (v.end - v.first)) return "invalid";
        rows.push_back(v);
    }
    if (!maps.eof() || maps.bad() || rows.empty()) return "invalid";
    std::size_t a = 0, b = 0;
    return encode([&](unsigned address) -> unsigned {
        const auto* guest = find_page(rows, a, base + address);
        const auto* host = find_page(rows, b, mirror + address);
        if (!host) return 0;
        unsigned bits = 1;
        if (host->mode[0] == 'r') bits |= 2;
        if (host->mode[1] == 'w') bits |= 4;
        if (host->mode[3] == 's') bits |= 8;
        if (host->inode) bits |= 16;
        if (guest && guest->mode[3] == 's' && (bits & 24) == 24 &&
            guest->inode == host->inode && guest->major_id == host->major_id &&
            guest->minor_id == host->minor_id &&
            guest->offset + (base + address - guest->first) ==
            host->offset + (mirror + address - host->first)) bits |= 32;
        return bits;
    });
}
}
