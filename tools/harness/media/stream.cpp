// SPDX-License-Identifier: GPL-2.0-or-later
#include "../helworks_io.h"
#include <fstream>
#include <iostream>

/// Stream a real input or sample the final byte of a sparse file into private scratch storage.
int main(int argc, char** argv)
{
    if (!helworks_io::startup()) return 64;
    if (argc == 1) return 0;
    if (argc != 4 || std::filesystem::exists(argv[2])) return 1;
    using P = helworks_io::Profile;
    auto& profile = helworks_io::profile();
    const auto running = [] { return false; };
    std::ifstream input(argv[1], std::ios::binary);
    std::fstream scratch(argv[2], std::ios::binary | std::ios::in | std::ios::out | std::ios::trunc);
    if (!input || !scratch) return 2;
    if (std::string_view(argv[3]) == "last")
    {
        const auto start = P::Clock::now();
        input.seekg(-1, std::ios::end);
        if (!input || input.tellg() <= std::streamoff(1ull << 32)) return 3;
        profile.complete(P::bd_seek, 1, start, running);
    }
    std::array<char, 256 * 1024> block, verify;
    std::streamoff offset = 0;
    while (input)
    {
        auto start = P::Clock::now();
        input.read(block.data(), block.size());
        const auto n = input.gcount();
        if (!n) break;
        profile.complete(P::bd_read, n, start, running);
        scratch.seekp(offset);
        start = P::Clock::now();
        if (!scratch.write(block.data(), n).flush()) return 4;
        profile.complete(P::hdd_write, n, start, running);
        scratch.seekg(offset);
        start = P::Clock::now();
        if (!scratch.read(verify.data(), n)) return 5;
        profile.complete(P::hdd_read, n, start, running);
        if (!std::equal(block.begin(), block.begin() + n, verify.begin())) return 6;
        offset += n;
    }
    if (!input.eof() || !offset) return 7;
    std::cout << profile.report() << '\n';
}
