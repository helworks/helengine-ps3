// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "vm_census.h"
#include "Crypto/sha256.h"
#include <cstdlib>
#include <dirent.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/vfs.h>
#include <unistd.h>

namespace ps3_video {
/// Only the readable extent of the pinned Demo Disc R5 video allocation.
constexpr unsigned extent = 59904u * 4096;
/// Start of the preallocated local video object in the VM.
constexpr unsigned base = 0xc0000000u;
/// The complete backing object also contains unallocated pages after the extent.
constexpr unsigned capacity = 0x10000000u;

/// Close each private descriptor on success and on every rejection path.
struct File {
    /// Descriptor owned by this scope, or -1 on failure.
    int fd;
    /// Release this descriptor without affecting the emulator's original copy.
    ~File() { if (fd >= 0) ::close(fd); }
};

/// Require both views of every captured byte to name the same file and offset.
inline bool identity(std::uintptr_t mirror, struct stat& id) {
    const std::uintptr_t starts[] = {mirror - (1ull << 32) + base, mirror + base};
    std::ifstream maps("/proc/self/maps");
    std::string line;
    unsigned view = 0;
    std::uintptr_t done = 0;
    while (std::getline(maps, line)) {
        ps3_census::Region v{};
        if (std::sscanf(line.c_str(), "%llx-%llx %4s %llx %x:%x %llu",
                        &v.first, &v.end, v.mode, &v.offset, &v.major_id,
                        &v.minor_id, &v.inode) != 7 || v.first >= v.end) return false;
        if (v.end <= starts[view] + done) continue;
        if (v.first != starts[view] + done || v.offset != done ||
            v.mode[3] != 's' || (view && v.mode[0] != 'r') || !v.inode) return false;
        const auto device = makedev(v.major_id, v.minor_id);
        if (!view && !done) {
            id.st_dev = device;
            id.st_ino = v.inode;
        }
        if (id.st_dev != device || id.st_ino != v.inode) return false;
        done = v.end - starts[view];
        if (done >= extent) {
            if (++view == 2) return true;
            done = 0;
        }
    }
    return false;
}

/// Accept only the still-open RPCS3 tmpfs object of exactly 256 MiB.
inline bool matches(int fd, const struct stat& expected) {
    struct stat s{};
    struct statfs fs{};
    return fd >= 0 && !::fstat(fd, &s) && S_ISREG(s.st_mode) && s.st_nlink == 0 &&
        s.st_dev == expected.st_dev && s.st_ino == expected.st_ino &&
        s.st_size == capacity && !::fstatfs(fd, &fs) && fs.f_type == 0x01021994;
}

/// Duplicate an existing matching handle. Never open guest addresses or device files.
inline int duplicate(const struct stat& expected) {
    auto* dir = ::opendir("/proc/self/fd");
    if (!dir) return -1;
    int result = -1;
    while (auto* entry = ::readdir(dir)) {
        if (entry->d_name[0] == '.') continue;
        const int fd = std::atoi(entry->d_name);
        if (!matches(fd, expected)) continue;
        result = ::fcntl(fd, F_DUPFD_CLOEXEC, 3);
        break;
    }
    ::closedir(dir);
    return result;
}

/// Read the backing in order. The second pass independently repeats its SHA-256.
inline std::string sweep(int source, int out) {
    mbedtls_sha256_context ctx;
    mbedtls_sha256_init(&ctx);
    bool ok = !mbedtls_sha256_starts_ret(&ctx, 0);
    std::vector<unsigned char> block(1u << 20);
    for (unsigned pos = 0; ok && pos < extent; pos += 1u << 20) {
        const auto size = static_cast<ssize_t>(block.size());
        ok = ::pread(source, block.data(), block.size(), pos) == size &&
            !mbedtls_sha256_update_ret(&ctx, block.data(), block.size()) &&
            (out < 0 || ::write(out, block.data(), block.size()) == size);
    }
    unsigned char hash[32]{};
    ok = ok && !mbedtls_sha256_finish_ret(&ctx, hash);
    mbedtls_sha256_free(&ctx);
    if (!ok) return {};
    std::string digest;
    for (auto byte : hash) {
        constexpr char digits[] = "0123456789abcdef";
        digest += digits[byte >> 4];
        digest += digits[byte & 15];
    }
    return digest;
}

/// Consume a single private request and bind its output to the current halt epoch.
template<class Flags, class Stable>
std::string capture(const char* path, std::uint64_t epoch, std::uintptr_t mirror,
                    Flags flags, Stable stable, const std::string& backing) {
    File dir{::open(path, O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC | O_RDONLY)};
    struct stat info{};
    if (!epoch || path[0] != '/' || ::fstat(dir.fd, &info) ||
        (info.st_mode & 0777) != 0700 || info.st_uid != ::geteuid()) return "directory";
    File req{::openat(dir.fd, "request", O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)};
    if (req.fd < 0) return errno == ENOENT ? "" : "open";
    char buf[80]{};
    if (::fstat(req.fd, &info) || !S_ISREG(info.st_mode) || info.st_uid != ::geteuid() ||
        info.st_size < 8 || info.st_size >= 80 || ::read(req.fd, buf, sizeof buf) != info.st_size ||
        ::unlinkat(dir.fd, "request", 0)) return "request";
    const std::string request(buf, info.st_size);
    const auto label = request.substr(0, request.find(':'));
    const auto phase = label.substr(0, label.find('-'));
    if ((phase != "boot" && phase != "menu" && phase != "scene") ||
        label.size() != phase.size()+2 || label[phase.size()] != '-' ||
        label.back() < '0' || label.back() > '7' ||
        request != label + ":" + std::to_string(epoch)) return "label";
    auto valid = [&]() {
        if (backing.find(':') == std::string::npos || !stable()) return false;
        for (unsigned offset = 0; offset < capacity; offset += 4096)
            if (flags(base + offset) != (offset < extent ? 163 : 0)) return false;
        return identity(mirror, info);
    };
    if (!valid()) return "mapping";
    File src{duplicate(info)};
    if (!matches(src.fd, info)) return "descriptor";
    File out{::openat(dir.fd, (label+".bin").c_str(),
        O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC | O_NOFOLLOW, 0600)};
    if (out.fd < 0) return "output";
    const auto digest = sweep(src.fd, out.fd);
    if (digest.empty() || ::fsync(out.fd)) return "write";
    if (!valid() || !matches(src.fd, info) || digest != sweep(src.fd, -1) ||
        !valid() || !matches(src.fd, info)) return "unstable";
    return request + ":" + std::to_string(extent) + ":" + digest;
}
}
